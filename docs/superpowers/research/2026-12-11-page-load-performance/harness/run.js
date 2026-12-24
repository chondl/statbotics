// Measurement runner. One browser at a time; every run writes one JSON record to data/.
//
//   node run.js loads   <scenarioId|all|focus|rest> <profile> <runs> [modes]
//        modes: comma list of cold,repeat,repeat-expired (default cold,repeat,repeat-expired)
//        Each run launches a new browser (cold), then navigates again in the same tab
//        (repeat), then clears the site's IndexedDB and navigates again (repeat-expired).
//   node run.js actions <actionId|all> <profile> <runs>
//   node run.js insite  <insiteId|all> <profile> <runs>
//   node run.js later   <scenarioId|all|focus|rest> <profile> <runs> [asfound|edgewarm]
//        semi-warm, reload inside and after the minute, with real 61 s waits (runLater)
//   node run.js trace   <scenarioId|focus> <profile> <runs>   (cold and repeat, with a
//        Chromium trace; writes the main-thread breakdown, not the raw trace)
//
// Nothing here writes anything but GET/HEAD traffic to the site (the page itself also
// sends its own analytics beacons, which the harness does not block).
const fs = require("fs");
const path = require("path");
const { chromium } = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
const { SCENARIOS, ACTIONS, INSITE, PROFILES } = require("./scenarios.js");
const { summarizeTrace } = require("./trace.js");

// The target: the site and data addresses the runner loads and reads its records against.
// The live mirror by default; PERF_SITE and PERF_DATA (both, or neither) point it elsewhere,
// and contained.mjs points it at the page suite's fakes with setTarget. Every address the
// runner uses comes from here: the page loads, the initiator and body names in a record, the
// edge-warming GETs and their Origin, and the data host the semi-warm runs pick files by.
const LIVE = { site: "https://statbotics.popcornpenguins.com", data: "https://data-statbotics.popcornpenguins.com" };

function targetOf(env) {
  const site = env.PERF_SITE;
  const data = env.PERF_DATA;
  if (!site && !data) return { ...LIVE };
  if (!site || !data) throw new Error("PERF_SITE and PERF_DATA are set together: " + (site ? "PERF_DATA" : "PERF_SITE") + " is missing");
  return { site: originOf(site, "PERF_SITE"), data: originOf(data, "PERF_DATA") };
}

function originOf(address, name) {
  const u = new URL(address);
  if (u.origin !== address.replace(/\/$/, "")) throw new Error(name + " must be an origin (scheme, host, port), not " + address);
  return u.origin;
}

let T = targetOf(process.env);
let SITE = T.site;
const setTarget = (t) => {
  T = { site: originOf(t.site, "site"), data: originOf(t.data, "data") };
  SITE = T.site;
};
const target = () => ({ ...T, dataHost: new URL(T.data).host });
const EXE = process.env.HOME + "/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome";
// PERF_DATA_DIR sends the records elsewhere (the after-the-build campaign: after/data).
const DATA = process.env.PERF_DATA_DIR || path.join(__dirname, "data");
const INIT = fs.readFileSync(path.join(__dirname, "initscript.js"), "utf8");
const CD_TIMEOUT_MS = 45000;


const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function header(headers, name) {
  if (!headers) return null;
  for (const k of Object.keys(headers)) if (k.toLowerCase() === name) return headers[k];
  return null;
}

// Records every request of the page target over CDP, with times in CDP milliseconds.
function netRecorder(cdp) {
  let recs = {};
  let order = [];
  const get = (id) => recs[id];
  cdp.on("Network.requestWillBeSent", (e) => {
    if (e.redirectResponse && recs[e.requestId]) {
      const old = recs[e.requestId];
      old.status = e.redirectResponse.status;
      old.redirectedTo = e.request.url;
      old.end = e.timestamp * 1000;
      recs[e.requestId + ":r" + order.length] = old;
    }
    const top = e.initiator && e.initiator.stack && e.initiator.stack.callFrames && e.initiator.stack.callFrames[0];
    recs[e.requestId] = {
      id: e.requestId,
      url: e.request.url,
      method: e.request.method,
      type: e.type,
      start: e.timestamp * 1000,
      initiator: e.initiator ? e.initiator.type : null,
      initiatorUrl: (top && top.url) || (e.initiator && e.initiator.url) || null,
      cacheMode: e.request.headers && (header(e.request.headers, "cache-control") || header(e.request.headers, "pragma")),
      decoded: 0,
    };
    order.push(e.requestId);
  });
  cdp.on("Network.requestServedFromCache", (e) => {
    const r = get(e.requestId);
    if (r) r.memoryCache = true;
  });
  cdp.on("Network.responseReceived", (e) => {
    const r = get(e.requestId);
    if (!r) return;
    const s = e.response;
    r.status = s.status;
    r.protocol = s.protocol;
    r.fromDiskCache = !!s.fromDiskCache;
    r.fromPrefetchCache = !!s.fromPrefetchCache;
    r.connectionReused = s.connectionReused;
    r.connectionId = s.connectionId;
    r.remote = s.remoteIPAddress ? "yes" : null;
    r.cf = header(s.headers, "cf-cache-status");
    r.cacheControl = header(s.headers, "cache-control");
    r.contentLength = header(s.headers, "content-length");
    r.contentEncoding = header(s.headers, "content-encoding");
    r.age = header(s.headers, "age");
    r.cfRay = header(s.headers, "cf-ray");
    r.mime = s.mimeType;
    if (s.timing) {
      const t = s.timing;
      r.timing = {
        requestTime: t.requestTime * 1000,
        dns: t.dnsStart >= 0 ? t.dnsEnd - t.dnsStart : null,
        connect: t.connectStart >= 0 ? t.connectEnd - t.connectStart : null,
        tls: t.sslStart >= 0 ? t.sslEnd - t.sslStart : null,
        sendStart: t.sendStart,
        headers: t.receiveHeadersEnd,
        queued: t.dnsStart >= 0 ? t.dnsStart : t.connectStart >= 0 ? t.connectStart : t.sendStart,
      };
    }
    r.responseAt = e.timestamp * 1000;
  });
  cdp.on("Network.responseReceivedExtraInfo", (e) => {
    const r = get(e.requestId);
    if (r && !r.cf) r.cf = header(e.headers, "cf-cache-status");
    if (r) r.statusRaw = e.statusCode;
  });
  cdp.on("Network.dataReceived", (e) => {
    const r = get(e.requestId);
    if (r) r.decoded += e.dataLength;
  });
  cdp.on("Network.loadingFinished", (e) => {
    const r = get(e.requestId);
    if (!r) return;
    r.end = e.timestamp * 1000;
    r.encoded = e.encodedDataLength;
  });
  cdp.on("Network.loadingFailed", (e) => {
    const r = get(e.requestId);
    if (!r) return;
    r.end = e.timestamp * 1000;
    r.failed = e.errorText + (e.canceled ? " (canceled)" : "") + (e.blockedReason ? " " + e.blockedReason : "");
  });
  return {
    reset() {
      recs = {};
      order = [];
    },
    all() {
      const seen = new Set();
      const out = [];
      for (const k of Object.keys(recs)) {
        if (seen.has(recs[k])) continue;
        seen.add(recs[k]);
        out.push(recs[k]);
      }
      return out.sort((a, b) => a.start - b.start);
    },
  };
}

async function setup(profileName, spec) {
  const browser = await chromium.launch({ executablePath: EXE, headless: true });
  return setupIn(browser, profileName, spec);
}

// A new browser context (its own cache, store and connections) in a running browser.
async function setupIn(browser, profileName, spec) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  await context.addInitScript({ content: INIT.split("__PERF_SPEC__").join(JSON.stringify(spec)) });
  return setupPage(context, profileName);
}

// A new page (tab) in a context, with the profile's throttling and the recorders.
async function setupPage(context, profileName) {
  const browser = context.browser();
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  const p = PROFILES[profileName];
  if (p) {
    await cdp.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: p.latency,
      downloadThroughput: p.down / 8,
      uploadThroughput: p.up / 8,
    });
    if (p.cpu && p.cpu !== 1) await cdp.send("Emulation.setCPUThrottlingRate", { rate: p.cpu });
  }
  const net = netRecorder(cdp);
  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(m.text().slice(0, 200));
  });
  page.on("pageerror", (e) => consoleErrors.push("pageerror: " + String(e.message).slice(0, 200)));
  return { browser, context, page, cdp, net, consoleErrors, settle: p && p.cpu > 1 ? 3000 : 1500 };
}

async function waitFor(page, expr, timeout) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const v = await page.evaluate(expr).catch(() => null);
    if (v !== null && v !== undefined && v !== false) return v;
    await sleep(100);
  }
  return null;
}

async function pageState(page) {
  return page.evaluate(() => {
    const nav = performance.getEntriesByType("navigation")[0];
    const S = window.__perf || {};
    const n = nav
      ? {
          type: nav.type,
          fetchStart: nav.fetchStart,
          dns: nav.domainLookupEnd - nav.domainLookupStart,
          connect: nav.connectEnd - nav.connectStart,
          tls: nav.secureConnectionStart > 0 ? nav.connectEnd - nav.secureConnectionStart : 0,
          requestStart: nav.requestStart,
          responseStart: nav.responseStart,
          responseEnd: nav.responseEnd,
          domInteractive: nav.domInteractive,
          dcl: nav.domContentLoadedEventStart,
          load: nav.loadEventStart,
          transferSize: nav.transferSize,
          protocol: nav.nextHopProtocol,
        }
      : null;
    return {
      nav: n,
      perf: JSON.parse(JSON.stringify(S)),
      url: location.href,
      rows: document.querySelectorAll("tbody tr").length,
    };
  });
}

// Converts CDP request records to page milliseconds (navigation start = 0).
function toPageTime(reqs, state, docUrl) {
  const doc = reqs.find((r) => r.type === "Document" && r.url.split("#")[0] === docUrl.split("#")[0]) || reqs.find((r) => r.type === "Document");
  let offset = null;
  let offsetFrom = null;
  if (doc && doc.timing && state.nav && state.nav.requestStart > 0) {
    offset = doc.timing.requestTime + doc.timing.sendStart - state.nav.requestStart;
    offsetFrom = "document sendStart = navigation requestStart";
  } else if (doc && state.nav) {
    offset = doc.start - state.nav.fetchStart;
    offsetFrom = "document requestWillBeSent = navigation fetchStart";
  }
  return { offset, offsetFrom, doc };
}

function shapeRequests(reqs, offset, origin0) {
  return reqs.map((r) => {
    const o = {
      url: r.url.length > 200 ? r.url.slice(0, 200) : r.url,
      host: (() => {
        try {
          return new URL(r.url).host;
        } catch (e) {
          return "";
        }
      })(),
      method: r.method,
      type: r.type,
      status: r.status ?? null,
      protocol: r.protocol ?? null,
      start: offset !== null ? r.start - offset - origin0 : null,
      sent: r.timing && offset !== null ? r.timing.requestTime + r.timing.sendStart - offset - origin0 : null,
      firstByte: r.timing && offset !== null ? r.timing.requestTime + r.timing.headers - offset - origin0 : null,
      end: r.end != null && offset !== null ? r.end - offset - origin0 : null,
      encoded: r.encoded ?? null,
      decoded: r.decoded,
      memoryCache: !!r.memoryCache,
      diskCache: !!r.fromDiskCache,
      prefetchCache: !!r.fromPrefetchCache,
      cf: r.cf ?? null,
      cacheControl: r.cacheControl ?? null,
      contentEncoding: r.contentEncoding ?? null,
      age: r.age ?? null,
      cfRay: r.cfRay ?? null,
      dns: r.timing ? r.timing.dns : null,
      connect: r.timing ? r.timing.connect : null,
      tls: r.timing ? r.timing.tls : null,
      connectionReused: r.connectionReused ?? null,
      connectionId: r.connectionId ?? null,
      initiator: r.initiator,
      initiatorUrl: r.initiatorUrl ? r.initiatorUrl.replace(SITE, "").slice(0, 120) : null,
      cacheMode: r.cacheMode ?? null,
      redirectedTo: r.redirectedTo ?? null,
      failed: r.failed ?? null,
    };
    return o;
  });
}

function rel(v, z) {
  return v === null || v === undefined ? null : v - z;
}

function buildRecord(base, state, reqsRaw, origin0, extra) {
  const { offset, offsetFrom } = toPageTime(reqsRaw, state, base.url);
  const P = state.perf || {};
  const z = origin0;
  const lcpBefore = (P.lcp || []).filter((l) => P.cd == null || l.t <= P.cd);
  return Object.assign(base, {
    finalUrl: state.url,
    ok: P.cd != null,
    origin0: z,
    offsetFrom,
    nav: state.nav,
    ttfb: state.nav && z === 0 ? state.nav.responseStart : null,
    fcp: z === 0 ? P.fcp : null,
    lcp: lcpBefore.length ? rel(lcpBefore[lcpBefore.length - 1].t, z) : null,
    lcpAll: (P.lcp || []).map((l) => ({ t: rel(l.t, z), size: l.size, el: l.el })),
    cdDom: rel(P.cdDom, z),
    cd: rel(P.cd, z),
    iframeLoaded: rel(P.iframeLoaded, z),
    longtasks: (P.longtasks || []).map((l) => ({ start: rel(l.start, z), dur: l.dur })),
    loaf: (P.loaf || []).map((l) => ({
      start: rel(l.start, z),
      dur: l.dur,
      blocking: l.blocking,
      renderStart: rel(l.renderStart, z),
      scripts: l.scripts.map((s) => Object.assign({}, s, { start: rel(s.start, z) })),
    })),
    bins: (P.bins || []).map((b) => ({
      url: b.url.replace(T.data, ""),
      bytes: b.bytes,
      chars: b.chars,
      bodyAt: rel(b.bodyAt, z),
      inflateMs: b.inflateMs,
      parseStart: rel(b.parseStart, z),
      parseMs: b.parseMs,
    })),
    idb: (P.idb || []).map((i) => ({ key: i.key, at: rel(i.at, z), syncMs: i.syncMs })),
    worker: (P.worker || []).map((w) => ({ ev: w.ev, at: rel(w.at, z), paintAt: rel(w.paintAt, z), url: w.url })),
    errors: P.errors || [],
    rows: state.rows,
    // After an action or in-site move, only the requests that started after it.
    requests: shapeRequests(reqsRaw, offset, z).filter((r) => z === 0 || (r.start !== null && r.start >= -1)),
  }, extra || {});
}

function save(rec) {
  const name = [rec.scenario, rec.mode, rec.profile, "r" + String(rec.run).padStart(2, "0")].join("__") + ".json";
  fs.writeFileSync(path.join(DATA, name), JSON.stringify(rec, null, 1));
  const f = (v) => (v == null ? "-" : Math.round(v));
  console.log(`${rec.scenario} ${rec.mode} ${rec.profile} r${rec.run}: ttfb ${f(rec.ttfb)} fcp ${f(rec.fcp)} cd ${f(rec.cd)} reqs ${rec.requests.length}${rec.ok ? "" : " NO CONTENT DRAWN"}`);
}

const stamp = () => new Date().toISOString();

// Removes the head script's hints; called while the page is still on the site (the
// origin's localStorage is reachable only from one of its documents). Returns how many.
async function clearHints(page) {
  return page.evaluate(() => {
    const ks = [];
    for (let i = 0; i < localStorage.length; i++) if (localStorage.key(i).startsWith("statbotics.current.v1:")) ks.push(localStorage.key(i));
    ks.forEach((k) => localStorage.removeItem(k));
    return ks.length;
  });
}

// One timed navigation (goto or reload) in an existing page, saved as one record.
async function timedLoad(env, sc, profile, run, mode, how, extra) {
  const { page, net, consoleErrors } = env;
  net.reset();
  consoleErrors.length = 0;
  const at = stamp();
  let err = null;
  try {
    if (how === "reload") await page.reload({ waitUntil: "commit", timeout: 60000 });
    else await page.goto(SITE + sc.path, { waitUntil: "commit", timeout: 60000 });
  } catch (e) {
    err = e.message.slice(0, 200);
  }
  const cd = await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
  const cdWall = Date.now();
  await sleep(env.settle + (sc.settleExtra || 0));
  const state = await pageState(page);
  const rec = buildRecord(
    { scenario: sc.id, kind: sc.kind, focus: sc.focus, mode, profile, run, at, url: SITE + sc.path, error: err || (cd ? null : "content drawn not seen in " + CD_TIMEOUT_MS + " ms") },
    state,
    net.all(),
    0,
    Object.assign({ consoleErrors: consoleErrors.slice(0, 20) }, extra || {})
  );
  save(rec);
  return cdWall;
}

// GET, from outside the browser, of the data-address files a page read at its earlier
// load (icon sheets aside), so that the edge location holds a current copy: stands for
// another reader at the same location in the last minute. Returns each file's
// cf-cache-status and location.
async function warmEdge(urls) {
  const out = [];
  for (const u of urls) {
    try {
      const r = await fetch(u, { headers: { Origin: SITE } });
      await r.arrayBuffer();
      out.push({ url: u.replace(T.data, ""), status: r.status, cf: r.headers.get("cf-cache-status"), loc: (r.headers.get("cf-ray") || "").split("-").pop() });
    } catch (e) {
      out.push({ url: u, error: String(e.message).slice(0, 100) });
    }
  }
  return out;
}

// The semi-warm and reload cases, all scenarios of one run in one browser, each in its
// own context (own cache, store and connections), with real waits:
//   prime         a first visit (not reported as cold: the browser is not new);
//   semi-warm     at least 61 s after the prime: about:blank, then the address again
//                 (the HTML is in the browser's cache, the data copies past their minute);
//   reload-inside page.reload() as soon as the semi-warm load has settled (seconds later);
//   reload-after  page.reload() at least 61 s after reload-inside, the page left on screen.
// With warm = true each semi-warm and reload-after load is preceded by warmEdge() over the
// data-address files of the prime, 1 s before, and the modes are suffixed "-edgewarm".
async function runLater(scs, profile, run, warm) {
  const WAIT = 61000;
  const sfx = warm ? "-edgewarm" : "";
  const browser = await chromium.launch({ executablePath: EXE, headless: true });
  try {
    const envs = [];
    for (const sc of scs) {
      const env = await setupIn(browser, profile, sc.pred);
      const primeAt = await timedLoad(env, sc, profile, run, "prime" + sfx, "goto");
      const rec = JSON.parse(fs.readFileSync(path.join(DATA, [sc.id, "prime" + sfx, profile, "r" + String(run).padStart(2, "0")].join("__") + ".json"), "utf8"));
      const warmUrls = rec.requests
        .filter((q) => q.host === target().dataHost && q.method === "GET" && !/icon_sheets\//.test(q.url))
        .map((q) => q.url);
      await env.page.goto("about:blank");
      envs.push({ sc, env, primeAt, warmUrls: [...new Set(warmUrls)] });
    }
    for (const e of envs) {
      const due = e.primeAt + WAIT - Date.now();
      if (due > 0) await sleep(due);
      let extra = { sincePrimeMs: Date.now() - e.primeAt };
      if (warm) {
        extra.edgeWarm = await warmEdge(e.warmUrls);
        await sleep(1000);
      }
      await timedLoad(e.env, e.sc, profile, run, "semi-warm" + sfx, "goto", extra);
      e.insideAt = await timedLoad(e.env, e.sc, profile, run, "reload-inside" + sfx, "reload");
    }
    for (const e of envs) {
      const due = e.insideAt + WAIT - Date.now();
      if (due > 0) await sleep(due);
      let extra = { sinceReloadInsideMs: Date.now() - e.insideAt };
      if (warm) {
        extra.edgeWarm = await warmEdge(e.warmUrls);
        await sleep(1000);
      }
      await timedLoad(e.env, e.sc, profile, run, "reload-after" + sfx, "reload", extra);
    }
  } finally {
    await browser.close();
  }
}

async function runLoads(sc, profile, run, modes) {
  const env = await setup(profile, sc.pred);
  const { browser, page, cdp, net, consoleErrors } = env;
  try {
    for (const mode of modes) {
      if (mode !== "cold") {
        // Since the performance build the store's hints for the head script live in
        // localStorage (statbotics.current.v1:*); they are part of the store.
        if (mode === "repeat-expired") await clearHints(page);
        await page.goto("about:blank");
        if (mode === "repeat-expired") {
          await cdp.send("Storage.clearDataForOrigin", { origin: SITE, storageTypes: "indexeddb" });
        }
      }
      net.reset();
      consoleErrors.length = 0;
      const at = stamp();
      let err = null;
      try {
        await page.goto(SITE + sc.path, { waitUntil: "commit", timeout: 60000 });
      } catch (e) {
        err = e.message.slice(0, 200);
      }
      const cd = await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
      await sleep(env.settle + (sc.settleExtra || 0));
      const state = await pageState(page);
      const rec = buildRecord(
        { scenario: sc.id, kind: sc.kind, focus: sc.focus, mode, profile, run, at, url: SITE + sc.path, error: err || (cd ? null : "content drawn not seen in " + CD_TIMEOUT_MS + " ms") },
        state,
        net.all(),
        0,
        { consoleErrors: consoleErrors.slice(0, 20) }
      );
      save(rec);
    }
  } finally {
    await browser.close();
  }
}

async function loadSource(env, url) {
  await env.page.goto(url, { waitUntil: "commit", timeout: 60000 });
  const ok = await waitFor(env.page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
  await sleep(env.settle);
  return ok;
}

async function runAction(a, profile, run) {
  const env = await setup(profile, a.pred);
  const { browser, page, net, consoleErrors } = env;
  try {
    const at = stamp();
    const srcOk = await loadSource(env, SITE + a.path);
    // The request log is kept (the document's timing places every request in page
    // time); buildRecord keeps only the requests that start after the action.
    consoleErrors.length = 0;
    let err = srcOk ? null : "source page content not drawn";
    if (a.act.type === "click-text") {
      await page.evaluate((text) => {
        const els = [...window.__M().querySelectorAll("button, a, div, li, span")].filter((e) => e.textContent.trim() === text && e.children.length === 0);
        window.__perfArm(null);
        window.__perfStartNow();
        els[0].click();
      }, a.act.text);
    } else if (a.act.type === "choose-team") {
      const input = page.locator("#__next .min-h-screen > :nth-child(2) input[id^='react-select-team-select-input']").first();
      await input.click();
      await input.fill(a.act.team);
      await sleep(1500);
      await page.evaluate((spec) => {
        window.__perfArm(spec);
        window.__perfStartNow();
      }, a.after);
      await page.keyboard.press("Enter");
    }
    let extra = {};
    if (a.sim) {
      // Wait for the worker to go quiet: no message for 3 s (60 s at most).
      const t0 = Date.now();
      let last = -1;
      let lastChange = Date.now();
      while (Date.now() - t0 < 60000) {
        const n = await page.evaluate(() => window.__perf.worker.length);
        if (n !== last) {
          last = n;
          lastChange = Date.now();
        }
        if (n > 1 && Date.now() - lastChange > 3000) break;
        await sleep(200);
      }
    } else {
      const ok = await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
      if (!ok) err = err || "content drawn not seen after the action";
    }
    await sleep(env.settle);
    const state = await pageState(page);
    const origin0 = state.perf.actionAt;
    const rec = buildRecord(
      { scenario: a.id, kind: a.kind, focus: false, mode: "action", profile, run, at, url: SITE + a.path, action: a.act, error: err },
      state,
      net.all(),
      origin0,
      { consoleErrors: consoleErrors.slice(0, 20) }
    );
    if (a.sim) {
      const msgs = rec.worker.filter((w) => w.ev === "msg");
      const create = rec.worker.find((w) => w.ev === "create" && w.at >= -5);
      rec.sim = {
        workerCreated: create ? create.at : null,
        messages: msgs.length,
        firstMsg: msgs.length ? msgs[0].at : null,
        lastMsg: msgs.length ? msgs[msgs.length - 1].at : null,
        drawn: msgs.length ? msgs[msgs.length - 1].paintAt : null,
      };
      rec.cd = rec.sim.drawn;
      rec.ok = rec.cd != null;
    }
    save(rec);
  } finally {
    await browser.close();
  }
}

async function runInsite(chain, profile, run) {
  const env = await setup(profile, chain.fromPred);
  const { browser, page, net, consoleErrors } = env;
  try {
    const at = stamp();
    const srcOk = await loadSource(env, SITE + chain.from);
    for (let i = 0; i < chain.steps.length; i++) {
      const st = chain.steps[i];
      consoleErrors.length = 0;
      let err = srcOk ? null : "source page content not drawn";
      if (st.back) {
        await page.evaluate((spec) => {
          window.__perfArm(spec);
          window.__perfStartNow();
          history.back();
        }, st.pred);
      } else {
        const found = await page.evaluate(
          ({ spec, sel, inMain }) => {
            const root = inMain ? window.__M() : document;
            const el = root.querySelector(sel);
            if (!el) return false;
            window.__perfArm(spec);
            window.__perfStartNow();
            el.click();
            return true;
          },
          { spec: st.pred, sel: st.sel, inMain: !!st.inMain }
        );
        if (!found) err = "link not found: " + st.sel;
      }
      const ok = await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
      if (!ok) err = err || "content drawn not seen after the move";
      await sleep(env.settle);
      const state = await pageState(page);
      const origin0 = state.perf.actionAt;
      const id = chain.steps.length > 1 ? "insite-" + st.name : chain.id;
      const rec = buildRecord(
        { scenario: id, kind: "in-site", focus: true, mode: "in-site", profile, run, at, url: SITE + chain.from, step: st.sel || "history.back()", error: err },
        state,
        net.all(),
        origin0,
        { consoleErrors: consoleErrors.slice(0, 20) }
      );
      save(rec);
    }
  } finally {
    await browser.close();
  }
}

async function runTrace(sc, profile, run) {
  const env = await setup(profile, sc.pred);
  const { browser, page, net } = env;
  try {
    for (const mode of ["cold", "repeat"]) {
      if (mode !== "cold") await page.goto("about:blank");
      net.reset();
      const at = stamp();
      await browser.startTracing(page, {
        categories: [
          "devtools.timeline",
          "disabled-by-default-devtools.timeline",
          "blink.user_timing",
          "v8.execute",
          "loading",
          "toplevel",
        ],
      });
      await page.goto(SITE + sc.path, { waitUntil: "commit", timeout: 60000 });
      await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
      await sleep(500);
      const buf = await browser.stopTracing();
      const state = await pageState(page);
      const summary = summarizeTrace(JSON.parse(buf.toString("utf8")), SITE);
      const rec = buildRecord(
        { scenario: sc.id, kind: sc.kind, focus: sc.focus, mode: "trace-" + mode, profile, run, at, url: SITE + sc.path, error: null },
        state,
        net.all(),
        0,
        { trace: summary }
      );
      save(rec);
      await sleep(env.settle);
    }
  } finally {
    await browser.close();
  }
}

function pick(list, which) {
  if (which === "all") return list;
  if (which === "focus") return list.filter((s) => s.focus);
  if (which === "rest") return list.filter((s) => !s.focus);
  const ids = which.split(",");
  const out = list.filter((s) => ids.includes(s.id));
  if (!out.length) throw new Error("no such id: " + which);
  return out;
}

// contained.mjs and its test load the runner's parts; only `node run.js …` measures.
module.exports = { targetOf, setTarget, target, setupIn, setupPage, waitFor, pageState, buildRecord, LIVE };
if (require.main !== module) return;

fs.mkdirSync(DATA, { recursive: true });
(async () => {
  const [cmd, which, profile, runsArg, modesArg] = process.argv.slice(2);
  const runs = Number(runsArg || 1);
  if (!(profile in PROFILES)) throw new Error("profile must be one of " + Object.keys(PROFILES).join(", "));
  const startRun = Number(process.env.START_RUN || 1);
  // Runs are interleaved across scenarios (run 1 of every scenario, then run 2, ...) so
  // that a slow minute at the edge spreads over all of them rather than hitting one.
  for (let run = startRun; run < startRun + runs; run++) {
    if (cmd === "loads") {
      const modes = (modesArg || "cold,repeat,repeat-expired").split(",");
      for (const sc of pick(SCENARIOS, which)) await runLoads(sc, profile, run, modes);
    } else if (cmd === "actions") {
      for (const a of pick(ACTIONS, which)) await runAction(a, profile, run);
    } else if (cmd === "insite") {
      for (const c of pick(INSITE, which)) await runInsite(c, profile, run);
    } else if (cmd === "later") {
      // modesArg: "asfound" (default) or "edgewarm".
      const kind = modesArg || "asfound";
      await runLater(pick(SCENARIOS, which), profile, run, kind === "edgewarm");
    } else if (cmd === "trace") {
      for (const sc of pick(SCENARIOS, which)) await runTrace(sc, profile, run);
    } else {
      throw new Error("unknown command " + cmd);
    }
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
