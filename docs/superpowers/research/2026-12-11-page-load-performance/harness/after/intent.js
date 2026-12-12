// Intent reads on the live site: in-site moves to past-season team and event pages this
// browser has never visited, with three arms that differ only in how long the pointer
// rests on the link before the click:
//   a  "no hover": the pointer moves onto the link and clicks at once (under the 80 ms dwell)
//   b  "rest 150": the pointer rests on the link 150 ms, then clicks
//   c  "rest 300": the pointer rests on the link 300 ms, then clicks
// Each move gets a new browser context (empty cache and store), loads its source page cold
// (an event page for a move to a team page, a team page for a move to an event page), then
// moves the real mouse. Timed from the click to content drawn on the destination, the same
// "content drawn" as run.js's in-site scenarios (initscript.js, the predicates of
// scenarios.js). Every destination is a past season's (2012 to 2019, never 2023, the
// trace's season), chosen at run time from the source page's links, never one named in
// an earlier campaign or used earlier in this one (used.json), so each is a first visit
// and likely an edge miss; the data response's cf-cache-status is recorded per move.
// Source events and destination events are regional or district events (as the trace's).
//
//   node harness/after/intent.js run <slots> [label]   one slot = six moves, one per arm
//                                                      and page kind, in rotated order
//   node harness/after/intent.js summary [label]       per arm and page kind
//
// Records: harness/after/data/intent-<label>/ (git-ignored by the research folder's data/
// rule). Event lists per season: EVENTS_DIR (the public API's /v3/events?year=Y, read
// once beforehand). Exclusions: EXCLUDE_FILE, one address fragment per line
// ("event/2016pawch", "team/254/2024"). Only GET traffic.
const fs = require("fs");
const path = require("path");
const { chromium } = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
const { PRED } = require("../scenarios.js");

const SITE = "https://statbotics.popcornpenguins.com";
const DATAH = "data-statbotics.popcornpenguins.com";
const EXE = process.env.HOME + "/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome";
const INIT = fs.readFileSync(path.join(__dirname, "..", "initscript.js"), "utf8");
const SEASONS = [2012, 2013, 2014, 2015, 2016, 2017, 2018, 2019];
const ARMS = { a: 0, b: 150, c: 300 };
const CD_TIMEOUT_MS = 30000;
const SETTLE_MS = 1500;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Pointer and click times in page time, for the rest actually given.
const LOG = `(() => {
  if (window.top !== window) return;
  const L = (window.__ptr = []);
  const a = (e) => { const el = e.target instanceof Element ? e.target.closest("a[href]") : null; return el ? el.getAttribute("href") : null; };
  for (const t of ["pointerover", "pointerdown", "click"])
    document.addEventListener(t, (e) => L.push({ t, at: performance.now(), href: a(e) }), true);
})();`;

function netRecorder(cdp) {
  const recs = {};
  cdp.on("Network.requestWillBeSent", (e) => {
    recs[e.requestId] = { url: e.request.url, type: e.type, method: e.request.method, start: e.timestamp * 1000 };
  });
  cdp.on("Network.responseReceived", (e) => {
    const r = recs[e.requestId];
    if (!r) return;
    const h = e.response.headers || {};
    const get = (n) => { for (const k of Object.keys(h)) if (k.toLowerCase() === n) return h[k]; return null; };
    r.status = e.response.status;
    r.cf = get("cf-cache-status");
    r.ray = get("cf-ray");
    r.age = get("age");
    r.fromCache = !!(e.response.fromDiskCache || e.response.fromPrefetchCache);
    if (e.response.timing) r.timing = { requestTime: e.response.timing.requestTime * 1000, sendStart: e.response.timing.sendStart, headers: e.response.timing.receiveHeadersEnd };
  });
  cdp.on("Network.loadingFinished", (e) => { const r = recs[e.requestId]; if (r) r.end = e.timestamp * 1000; });
  cdp.on("Network.loadingFailed", (e) => { const r = recs[e.requestId]; if (r) { r.end = e.timestamp * 1000; r.failed = e.errorText; } });
  return () => Object.values(recs).sort((x, y) => x.start - y.start);
}

async function waitFor(page, expr, timeout) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    const v = await page.evaluate(expr).catch(() => null);
    if (v) return v;
    await sleep(50);
  }
  return null;
}

function seasonEvents(dir, year, excluded) {
  const all = JSON.parse(fs.readFileSync(path.join(dir, year + ".json"), "utf8"));
  // Regional and district events of a size like the trace's; a fixed shuffle by key.
  const h = (s) => [...s].reduce((x, c) => (x * 31 + c.charCodeAt(0)) >>> 0, 7);
  return all
    .filter((e) => /regional|district/.test(e.type || "") && !/cmp/.test(e.type || "") && e.num_teams >= 24 && e.num_teams <= 66)
    .map((e) => e.key)
    .filter((k) => !excluded.has("event/" + k))
    .sort((x, y) => h(x) - h(y));
}

// Every regional and district event of the season: the only event pages a move goes to
// (the trace's were such events; championship divisions are larger files).
const KINDS = new Set();
function allowEvents(dir) {
  for (const y of SEASONS)
    for (const e of JSON.parse(fs.readFileSync(path.join(dir, y + ".json"), "utf8")))
      if (/regional|district/.test(e.type || "") && !/cmp/.test(e.type || "")) KINDS.add("event/" + e.key);
}

async function newEnv(browser, pred) {
  const context = await browser.newContext({ viewport: { width: 1366, height: 900 } });
  await context.addInitScript({ content: INIT.split("__PERF_SPEC__").join(JSON.stringify(pred)) });
  await context.addInitScript({ content: LOG });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  const reqs = netRecorder(cdp);
  const consoleErrors = [];
  page.on("console", (m) => { if (m.type() === "error") consoleErrors.push(m.text().slice(0, 200)); });
  page.on("pageerror", (e) => consoleErrors.push("pageerror: " + String(e.message).slice(0, 200)));
  return { context, page, reqs, consoleErrors };
}

async function openSource(env, addr) {
  await env.page.goto(SITE + addr, { waitUntil: "commit", timeout: 60000 });
  const ok = await waitFor(env.page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
  await sleep(SETTLE_MS);
  return !!ok;
}

// Links of the main column matching re, in page order, unique.
async function links(page, re) {
  const hrefs = await page.evaluate(() => [...window.__M().querySelectorAll("a[href]")].map((a) => a.getAttribute("href")));
  return [...new Set(hrefs.filter((h) => re.test(h)))];
}

// A point outside every link: the pointer rests there before the move.
async function restPoint(page) {
  return page.evaluate(() => {
    for (let y = 300; y < 880; y += 20)
      for (const x of [4, 8, 16, 1350, 1360]) {
        const el = document.elementFromPoint(x, y);
        if (el && !el.closest("a[href]")) return { x, y };
      }
    return { x: 4, y: 300 };
  });
}

async function move(browser, mv, used, excluded, dataDir, run) {
  const kindPred = mv.kind === "team" ? PRED.team : PRED.event;
  const env = await newEnv(browser, mv.kind === "team" ? PRED.event : PRED.team);
  const at = new Date().toISOString();
  const rec = { kind: mv.kind, arm: mv.arm, restAsked: ARMS[mv.arm], run, at, source: mv.source, tried: mv.tried || [] };
  try {
    const srcOk = await openSource(env, mv.source);
    if (!srcOk) return Object.assign(rec, { error: "source not drawn" });
    const year = mv.year;
    const re = mv.kind === "team" ? new RegExp("^/team/\\d+/" + year + "$") : new RegExp("^/event/" + year + "[a-z0-9]+$");
    const cands = (await links(env.page, re)).filter((h) => !used.has(h.slice(1)) && !excluded.has(h.slice(1)) && h !== mv.source && (mv.kind === "team" || KINDS.has(h.slice(1))));
    rec.candidates = cands.length;
    if (!cands.length) return Object.assign(rec, { error: "no unused link" });
    const href = cands[Math.floor(cands.length / 2)];
    rec.target = href;
    used.add(href.slice(1));
    const key = mv.kind === "team" ? new RegExp("/hist/\\d+/team" + href.slice(5) + "\\.bin") : new RegExp("/hist/\\d+/event/" + href.slice(7) + "\\.bin");
    const page = env.page;
    const p0 = await restPoint(page);
    await page.mouse.move(p0.x, p0.y);
    await page.evaluate((h) => { const el = [...window.__M().querySelectorAll("a[href]")].find((a) => a.getAttribute("href") === h); el.scrollIntoView({ block: "center" }); }, href);
    await sleep(400);
    const box = await page.evaluate((h) => {
      const el = [...window.__M().querySelectorAll("a[href]")].find((a) => a.getAttribute("href") === h);
      const r = el.getBoundingClientRect();
      return { x: r.left + Math.min(r.width / 2, 12), y: r.top + r.height / 2 };
    }, href);
    const before = env.reqs().length;
    await page.evaluate((spec) => { window.__perfArm(spec); window.__ptr.length = 0; }, kindPred);
    await page.mouse.move(box.x, box.y);
    if (ARMS[mv.arm]) await sleep(ARMS[mv.arm]);
    await page.mouse.down();
    await page.mouse.up();
    const cd = await waitFor(page, "window.__perf && window.__perf.cd", CD_TIMEOUT_MS);
    await sleep(SETTLE_MS);
    const st = await page.evaluate(() => ({ perf: { cd: window.__perf.cd, actionAt: window.__perf.actionAt }, ptr: window.__ptr, url: location.pathname, nav: performance.getEntriesByType("navigation")[0].requestStart, status: /Could not load this page/.test(document.body.innerText) }));
    const all = env.reqs();
    const doc = all.find((r) => r.type === "Document" && r.timing);
    const offset = doc ? doc.timing.requestTime + doc.timing.sendStart - st.nav : null;
    const rel = (v) => (v == null || offset == null ? null : Math.round(v - offset - st.perf.actionAt));
    const over = st.ptr.find((e) => e.t === "pointerover" && e.href === href);
    const click = st.ptr.find((e) => e.t === "click");
    const after = all.slice(before).filter((r) => r.url.includes(DATAH));
    const hits = all.filter((r) => key.test(r.url));
    const d = hits[0];
    Object.assign(rec, {
      ok: cd != null && st.url === href,
      finalUrl: st.url,
      cd: cd != null ? Math.round(st.perf.cd - st.perf.actionAt) : null,
      rest: over && click ? Math.round(click.at - over.at) : null,
      statusLine: st.status,
      consoleErrors: env.consoleErrors,
      dataRequests: hits.length,
      data: d ? { url: d.url.replace("https://" + DATAH, ""), status: d.status, cf: d.cf, age: d.age, loc: (d.ray || "").split("-").pop(), start: rel(d.start), firstByte: d.timing ? rel(d.timing.requestTime + d.timing.headers) : null, end: rel(d.end) } : null,
      arrivedBeforeClick: d && d.end != null ? rel(d.end) <= 0 : null,
      afterClick: after.map((r) => ({ url: r.url.replace("https://" + DATAH, "").slice(0, 90), start: rel(r.start), status: r.status, cf: r.cf })),
    });
    if (!rec.ok) rec.error = cd == null ? "content drawn not seen" : "wrong page " + st.url;
    return rec;
  } catch (e) {
    return Object.assign(rec, { error: String(e.message).slice(0, 200) });
  } finally {
    fs.writeFileSync(path.join(dataDir, `intent-${rec.kind}__${rec.arm}__direct__r${String(run).padStart(2, "0")}.json`), JSON.stringify(rec, null, 1));
    const f = (v) => (v == null ? "-" : v);
    console.log(`${rec.kind} ${rec.arm} r${run} ${f(rec.target)} rest ${f(rec.rest)} cd ${f(rec.cd)} data ${rec.data ? rec.data.cf + " " + rec.data.start + ".." + rec.data.end : "-"} n${f(rec.dataRequests)}${rec.error ? " ERROR " + rec.error : ""}`);
    await env.context.close();
  }
}

// Source page for a move to an event page: a team page of the season, its team taken from
// a source event page's team links of the same season (passed in from the team moves).
async function runAll(slots, label) {
  const dataDir = path.join(__dirname, "data", "intent-" + label);
  fs.mkdirSync(dataDir, { recursive: true });
  const usedFile = path.join(__dirname, "data", "intent-used.json");
  const used = new Set(fs.existsSync(usedFile) ? JSON.parse(fs.readFileSync(usedFile, "utf8")) : []);
  const excluded = new Set(fs.readFileSync(process.env.EXCLUDE_FILE, "utf8").split("\n").map((s) => s.trim()).filter(Boolean));
  allowEvents(process.env.EVENTS_DIR);
  const pools = {};
  for (const y of SEASONS) pools[y] = seasonEvents(process.env.EVENTS_DIR, y, excluded).filter((k) => !used.has("event/" + k));
  // ONLY="event:c" runs one cell (to make up a move whose attempts all failed; START_RUN names its run).
  const order = process.env.ONLY ? process.env.ONLY.split(",") : ["team:a", "team:b", "team:c", "event:a", "event:b", "event:c"];
  const browser = await chromium.launch({ executablePath: EXE, headless: true });
  let n = 0;
  const startRun = Number(process.env.START_RUN || 1);
  try {
    for (let s = 0; s < slots; s++) {
      const run = startRun + s;
      const rot = order.slice(s % 6).concat(order.slice(0, s % 6));
      for (const item of rot) {
        const [kind, arm] = item.split(":");
        const year = SEASONS[n++ % SEASONS.length];
        let rec = null;
        const tried = [];
        for (let attempt = 0; attempt < 6 && !(rec && rec.target); attempt++) {
          const ev = pools[year].shift();
          if (!ev) break;
          used.add("event/" + ev);
          let source = "/event/" + ev;
          if (kind === "event") {
            // A team of that event; its page lists its other events of the season.
            const env = await newEnv(browser, PRED.event);
            await openSource(env, source).catch(() => false);
            const teams = (await links(env.page, new RegExp("^/team/\\d+/" + year + "$")).catch(() => [])).filter((h) => !used.has(h.slice(1)) && !excluded.has(h.slice(1)));
            await env.context.close();
            if (!teams.length) { tried.push(source + " (no team)"); continue; }
            source = teams[(attempt * 7) % teams.length];
            used.add(source.slice(1));
          }
          rec = await move(browser, { kind, arm, year, source, tried }, used, excluded, dataDir, run);
          if (!rec.target) tried.push(source + " (" + (rec.error || "?") + ")");
        }
        fs.writeFileSync(usedFile, JSON.stringify([...used]));
      }
    }
  } finally {
    await browser.close();
  }
}

function summary(label) {
  const dir = path.join(__dirname, "data", "intent-" + label);
  const recs = fs.readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")));
  const med = (a) => { const s = [...a].sort((x, y) => x - y); const m = Math.floor(s.length / 2); return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  for (const kind of ["team", "event"])
    for (const arm of ["a", "b", "c"]) {
      const rs = recs.filter((r) => r.kind === kind && r.arm === arm).sort((x, y) => x.run - y.run);
      const ok = rs.filter((r) => r.ok);
      const cds = ok.map((r) => r.cd);
      const miss = ok.filter((r) => r.data && r.data.cf === "MISS").length;
      const arrived = ok.filter((r) => r.arrivedBeforeClick).length;
      const once = ok.filter((r) => r.dataRequests === 1).length;
      const atClick = ok.filter((r) => r.data && r.data.start > 0).length;
      const rests = ok.map((r) => r.rest).filter((v) => v != null);
      console.log(`${kind} ${arm}: n ${ok.length}/${rs.length} median ${cds.length ? Math.round(med(cds)) : "-"} max ${cds.length ? Math.max(...cds) : "-"} | miss ${miss}/${ok.length} | arrived before click ${arrived} | file once ${once} | file started after the click ${atClick} | rest ${rests.length ? Math.min(...rests) + "-" + Math.max(...rests) : "-"}`);
      console.log(`   cd: ${ok.map((r) => r.cd).join(", ")}`);
      console.log(`   cf: ${ok.map((r) => (r.data ? r.data.cf : "-")).join(", ")}`);
      console.log(`   data start..end vs click: ${ok.map((r) => (r.data ? r.data.start + ".." + r.data.end : "-")).join(", ")}`);
      const errs = rs.filter((r) => !r.ok || r.statusLine || (r.consoleErrors || []).length);
      for (const r of errs) console.log(`   ! r${r.run} ${r.target || r.source}: ${r.error || ""} ${r.statusLine ? "STATUS LINE" : ""} ${(r.consoleErrors || []).join(" | ")}`);
    }
  const locs = new Set(recs.filter((r) => r.data).map((r) => r.data.loc));
  const times = recs.map((r) => r.at).sort();
  console.log(`edge locations of the data responses: ${[...locs].join(", ")}; first ${times[0]} last ${times[times.length - 1]}`);
}

const [cmd, a1, a2] = process.argv.slice(2);
if (cmd === "run") runAll(Number(a1 || 1), a2 || "ship4").catch((e) => { console.error(e); process.exit(1); });
else if (cmd === "summary") summary(a1 || "ship4");
else { console.error("usage: intent.js run <slots> [label] | summary [label]"); process.exit(2); }
