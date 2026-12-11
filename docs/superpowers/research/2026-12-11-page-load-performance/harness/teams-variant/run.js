// Runner for strand H, the Teams page variants. A parameterised copy of ../run.js's
// `loads` command (same instrumentation: ../initscript.js unchanged, the same predicate
// for content drawn from ../scenarios.js, the same request recorder), with:
//   - the base address given per variant, so a local build can be measured like the site;
//   - the profiles `direct` and `cpu4` (CPU slowed 4x, no network emulation);
//   - a light Chromium trace of every load (categories toplevel and blink.user_timing
//     only), from which the main thread's top-level tasks are kept, to compute busy time
//     over any window. Set TRACE=0 to run without it.
//
//   node run.js <variants> <scenarios> <profiles> <runs> [modes]
//     variants: comma list of name=baseAddress, e.g. live=https://statbotics.popcornpenguins.com,V0=http://localhost:6240
//     scenarios: comma list of teams-2026,teams-2027
//     profiles: comma list of direct,cpu4
//     modes: comma list of cold,repeat,repeat-expired (default all three)
// Runs are interleaved: run 1 of every variant, scenario and profile, then run 2, ...,
// so that a slow minute at the edge or on the machine spreads over all variants.
// Records: data/<variant>/<scenario>__<mode>__<profile>__rNN.json
// Only GET traffic (plus the page's own analytics beacons, as in ../run.js).
const fs = require("fs");
const path = require("path");
const { chromium } = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
const { SCENARIOS } = require("../scenarios.js");

const EXE = process.env.HOME + "/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome";
const DATA = path.join(__dirname, "data");
const INIT = fs.readFileSync(path.join(__dirname, "..", "initscript.js"), "utf8");
const CD_TIMEOUT_MS = 45000;
const TRACE = process.env.TRACE !== "0";
const PROFILES = { direct: null, cpu4: { cpu: 4 } };

const FIRST_LINK = `(() => {
  if (window.top !== window) return;
  window.__firstTeamHref = null;
  const mo = new MutationObserver(() => {
    const a = document.querySelector('tbody tr a[href^="/team/"]');
    if (a) { window.__firstTeamHref = a.getAttribute("href"); mo.disconnect(); }
  });
  mo.observe(document, { subtree: true, childList: true });
})();`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function header(headers, name) {
  if (!headers) return null;
  for (const k of Object.keys(headers)) if (k.toLowerCase() === name) return headers[k];
  return null;
}

// As ../run.js netRecorder.
function netRecorder(cdp) {
  let recs = {};
  const get = (id) => recs[id];
  cdp.on("Network.requestWillBeSent", (e) => {
    if (e.redirectResponse && recs[e.requestId]) {
      const old = recs[e.requestId];
      old.status = e.redirectResponse.status;
      old.redirectedTo = e.request.url;
      old.end = e.timestamp * 1000;
      recs[e.requestId + ":r" + Object.keys(recs).length] = old;
    }
    recs[e.requestId] = {
      url: e.request.url,
      method: e.request.method,
      type: e.type,
      start: e.timestamp * 1000,
      initiator: e.initiator ? e.initiator.type : null,
      decoded: 0,
    };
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
    r.connectionReused = s.connectionReused;
    r.cf = header(s.headers, "cf-cache-status");
    r.cfRay = header(s.headers, "cf-ray");
    if (s.timing) {
      const t = s.timing;
      r.timing = {
        requestTime: t.requestTime * 1000,
        connect: t.connectStart >= 0 ? t.connectEnd - t.connectStart : null,
        sendStart: t.sendStart,
        headers: t.receiveHeadersEnd,
      };
    }
  });
  cdp.on("Network.responseReceivedExtraInfo", (e) => {
    const r = get(e.requestId);
    if (r && !r.cf) r.cf = header(e.headers, "cf-cache-status");
    if (r && !r.cfRay) r.cfRay = header(e.headers, "cf-ray");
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
    r.failed = e.errorText + (e.canceled ? " (canceled)" : "");
  });
  return {
    reset() {
      recs = {};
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
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  await context.addInitScript({ content: INIT.split("__PERF_SPEC__").join(JSON.stringify(spec)) });
  // Strand H's own check: the address of the first team link that appears in a table,
  // to confirm which season's rows made content drawn.
  await context.addInitScript({ content: FIRST_LINK });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  const p = PROFILES[profileName];
  if (p && p.cpu && p.cpu !== 1) await cdp.send("Emulation.setCPUThrottlingRate", { rate: p.cpu });
  const net = netRecorder(cdp);
  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(m.text().slice(0, 200));
  });
  page.on("pageerror", (e) => consoleErrors.push("pageerror: " + String(e.message).slice(0, 200)));
  return { browser, page, cdp, net, consoleErrors, settle: p && p.cpu > 1 ? 3000 : 1500 };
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
    return {
      nav: nav
        ? {
            fetchStart: nav.fetchStart,
            requestStart: nav.requestStart,
            responseStart: nav.responseStart,
            responseEnd: nav.responseEnd,
            domInteractive: nav.domInteractive,
          }
        : null,
      timeOrigin: performance.timeOrigin,
      perf: JSON.parse(JSON.stringify(S)),
      url: location.href,
      rows: document.querySelectorAll("tbody tr").length,
      // Which tab bodies are in the DOM (V1 mounts only the shown one).
      mountedTabBodies: document.querySelectorAll("#__next .shadow > div").length,
      firstTeamHref: window.__firstTeamHref,
    };
  });
}

// The main thread's top-level tasks of the page's renderer, in page time (ms after
// navigationStart), from a trace with categories toplevel and blink.user_timing.
function topLevelTasks(trace, base) {
  const ev = Array.isArray(trace) ? trace : trace.traceEvents;
  const navs = ev.filter((e) => e.name === "navigationStart" && e.args && e.args.data && String(e.args.data.documentLoaderURL || "").startsWith(base));
  if (!navs.length) return { error: "no navigationStart for the base address" };
  const nav = navs[navs.length - 1];
  const pid = nav.pid;
  const tid = nav.tid;
  const t0 = nav.ts;
  const xs = ev.filter((e) => e.pid === pid && e.tid === tid && e.ph === "X" && e.dur !== undefined && e.ts + e.dur > t0).sort((a, b) => a.ts - b.ts);
  const tasks = [];
  let openEnd = -Infinity;
  for (const e of xs) {
    if (e.ts < openEnd) continue; // nested in an open top-level event
    openEnd = e.ts + e.dur;
    const start = (Math.max(e.ts, t0) - t0) / 1000;
    const dur = (e.ts + e.dur - Math.max(e.ts, t0)) / 1000;
    if (dur >= 0.05) tasks.push([Math.round(start * 100) / 100, Math.round(dur * 100) / 100]);
  }
  return { tasks };
}

function shape(reqs, offset) {
  return reqs.map((r) => ({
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
    start: offset !== null ? r.start - offset : null,
    sent: r.timing && offset !== null ? r.timing.requestTime + r.timing.sendStart - offset : null,
    firstByte: r.timing && offset !== null ? r.timing.requestTime + r.timing.headers - offset : null,
    end: r.end != null && offset !== null ? r.end - offset : null,
    encoded: r.encoded ?? null,
    decoded: r.decoded,
    memoryCache: !!r.memoryCache,
    diskCache: !!r.fromDiskCache,
    cf: r.cf ?? null,
    cfRay: r.cfRay ?? null,
    connect: r.timing ? r.timing.connect : null,
    connectionReused: r.connectionReused ?? null,
    initiator: r.initiator,
    failed: r.failed ?? null,
  }));
}

function buildRecord(base, state, reqsRaw, extra) {
  const doc = reqsRaw.find((r) => r.type === "Document");
  let offset = null;
  if (doc && doc.timing && state.nav && state.nav.requestStart > 0) offset = doc.timing.requestTime + doc.timing.sendStart - state.nav.requestStart;
  else if (doc && state.nav) offset = doc.start - state.nav.fetchStart;
  const P = state.perf || {};
  return Object.assign(base, {
    finalUrl: state.url,
    ok: P.cd != null,
    origin0: 0,
    nav: state.nav,
    ttfb: state.nav ? state.nav.responseStart : null,
    fcp: P.fcp,
    cdDom: P.cdDom,
    cd: P.cd,
    longtasks: (P.longtasks || []).map((l) => ({ start: l.start, dur: l.dur })),
    loaf: (P.loaf || []).map((l) => ({ start: l.start, dur: l.dur, blocking: l.blocking, renderStart: l.renderStart })),
    bins: (P.bins || []).map((b) => ({ url: b.url, bytes: b.bytes, chars: b.chars, bodyAt: b.bodyAt, inflateMs: b.inflateMs, parseStart: b.parseStart, parseMs: b.parseMs })),
    idb: (P.idb || []).map((i) => ({ key: i.key, at: i.at, syncMs: i.syncMs })),
    errors: P.errors || [],
    rows: state.rows,
    mountedTabBodies: state.mountedTabBodies,
    firstTeamHref: state.firstTeamHref,
    requests: shape(reqsRaw, offset),
  }, extra || {});
}

function save(variant, rec) {
  const dir = path.join(DATA, variant);
  fs.mkdirSync(dir, { recursive: true });
  const name = [rec.scenario, rec.mode, rec.profile, "r" + String(rec.run).padStart(2, "0")].join("__") + ".json";
  fs.writeFileSync(path.join(dir, name), JSON.stringify(rec));
  const f = (v) => (v == null ? "-" : Math.round(v));
  console.log(`${variant} ${rec.scenario} ${rec.mode} ${rec.profile} r${rec.run}: ttfb ${f(rec.ttfb)} cd ${f(rec.cd)} tabs ${rec.mountedTabBodies} first ${rec.firstTeamHref} reqs ${rec.requests.length}${rec.ok ? "" : " NO CONTENT DRAWN"}${rec.consoleErrors.length ? " console errors " + rec.consoleErrors.length : ""}`);
}

async function runLoads(variant, baseUrl, sc, profile, run, modes) {
  const env = await setup(profile, sc.pred);
  const { browser, page, cdp, net, consoleErrors } = env;
  try {
    for (const mode of modes) {
      if (mode !== "cold") {
        await page.goto("about:blank");
        if (mode === "repeat-expired") await cdp.send("Storage.clearDataForOrigin", { origin: new URL(baseUrl).origin, storageTypes: "indexeddb" });
      }
      net.reset();
      consoleErrors.length = 0;
      const at = new Date().toISOString();
      if (TRACE) await browser.startTracing(page, { categories: ["toplevel", "blink.user_timing"] });
      let err = null;
      try {
        await page.goto(baseUrl + sc.path, { waitUntil: "commit", timeout: 60000 });
      } catch (e) {
        err = e.message.slice(0, 200);
      }
      const cd = await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
      await sleep(env.settle);
      let main = null;
      if (TRACE) {
        const buf = await browser.stopTracing();
        main = topLevelTasks(JSON.parse(buf.toString("utf8")), baseUrl);
      }
      const state = await pageState(page);
      const rec = buildRecord(
        { variant, scenario: sc.id, kind: sc.kind, mode, profile, run, at, url: baseUrl + sc.path, traced: TRACE, error: err || (cd ? null : "content drawn not seen in " + CD_TIMEOUT_MS + " ms") },
        state,
        net.all(),
        { consoleErrors: consoleErrors.slice(0, 20), main }
      );
      save(variant, rec);
    }
  } finally {
    await browser.close();
  }
}

(async () => {
  const [variantsArg, scArg, profArg, runsArg, modesArg] = process.argv.slice(2);
  const variants = variantsArg.split(",").map((v) => {
    const i = v.indexOf("=");
    return [v.slice(0, i), v.slice(i + 1)];
  });
  const scs = scArg.split(",").map((id) => {
    const s = SCENARIOS.find((x) => x.id === id);
    if (!s) throw new Error("no such scenario " + id);
    return s;
  });
  const profs = profArg.split(",");
  for (const p of profs) if (!(p in PROFILES)) throw new Error("profile must be one of " + Object.keys(PROFILES).join(", "));
  const runs = Number(runsArg || 1);
  const modes = (modesArg || "cold,repeat,repeat-expired").split(",");
  const startRun = Number(process.env.START_RUN || 1);
  for (let run = startRun; run < startRun + runs; run++) {
    for (const p of profs) for (const sc of scs) for (const [name, base] of variants) await runLoads(name, base, sc, p, run, modes);
  }
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
