// Computes every figure of strand H's result from data/<variant>/*.json and writes each
// block between <!-- gen:NAME --> and <!-- /gen:NAME --> markers of the result file.
//   node report.js [resultFile]
const fs = require("fs");
const path = require("path");

const DATA = path.join(__dirname, "data");
const RESULT = process.argv[2] || path.join(__dirname, "..", "..", "orchestration", "results", "H-teams-past-season.md");
const DATA_HOST = "data-statbotics.popcornpenguins.com";
const SITE_HOST = "statbotics.popcornpenguins.com";
const VARIANTS = ["live", "V0", "V1", "V2", "V3"];
const MODES = ["cold", "repeat", "repeat-expired"];
const PROFS = ["direct", "cpu4"];
const SCS = ["teams-2026", "teams-2027"];

const recs = [];
for (const v of fs.existsSync(DATA) ? fs.readdirSync(DATA) : []) {
  for (const f of fs.readdirSync(path.join(DATA, v))) if (f.endsWith(".json")) recs.push(JSON.parse(fs.readFileSync(path.join(DATA, v, f), "utf8")));
}

// ---------- helpers ----------
const sorted = (a) => a.filter((v) => v !== null && v !== undefined && !Number.isNaN(v)).sort((x, y) => x - y);
function median(a) {
  const s = sorted(a);
  if (!s.length) return null;
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}
const max = (a) => (sorted(a).length ? sorted(a).slice(-1)[0] : null);
const min = (a) => (sorted(a).length ? sorted(a)[0] : null);
const r0 = (v) => (v === null || v === undefined ? "–" : Math.round(v).toLocaleString("en-US"));
const table = (head, rows) => ["| " + head.join(" | ") + " |", "|" + head.map(() => "---").join("|") + "|", ...rows.map((r) => "| " + r.join(" | ") + " |")].join("\n");
const pt = (iso) => {
  const parts = new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", weekday: "short", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).formatToParts(new Date(iso));
  const g = (t) => parts.find((p) => p.type === t).value;
  return `${g("weekday")} ${g("month")}-${g("day")} ${g("hour")}:${g("minute")} PT`;
};
const baseVariant = (r) => r.variant.replace(/-traced$/, "");
const traced = (r) => /-traced$/.test(r.variant);

// Content drawn as strand A reports it: the end of the first frame after the predicate
// held, never before First Contentful Paint.
function cdOf(r) {
  if (!r.ok || r.cd == null) return null;
  return r.fcp ? Math.max(r.cd, r.fcp) : r.cd;
}
const isData = (q) => q.host === DATA_HOST || /\/local-data\//.test(q.url);
const isIcon = (q) => /\/icons\//.test(q.url);

// Strand A's phases (../report.js phasesOf), with the local first file counted as data.
function phases(r) {
  const cd = cdOf(r);
  if (cd === null || !r.nav) return null;
  const reqs = r.requests;
  const data = reqs.filter((q) => isData(q) && q.start !== null);
  const before = data.filter((q) => q.end !== null && q.end <= r.cdDom && !isIcon(q));
  const tData = before.length ? Math.max(...before.map((q) => q.end)) : null;
  const parsed = (r.bins || []).filter((b) => b.parseStart !== null && b.parseStart <= r.cdDom).map((b) => b.parseStart + b.parseMs);
  const tParsed = parsed.length ? Math.max(...parsed) : null;
  const manifest = data.find((q) => /\/manifest\.bin$/.test(q.url));
  return {
    cd,
    dataArrived: tData,
    // Render phase: last data file before content drawn arrived, to content drawn.
    render: tData !== null ? cd - tData : null,
    // Strand A's "render": from the end of the last parse before content drawn.
    renderAfterParse: tParsed !== null && tData !== null ? cd - Math.max(tParsed, tData) : null,
    inflateParse: tParsed !== null && tData !== null ? Math.max(0, tParsed - tData) : null,
    indexEnd: manifest && manifest.end !== null ? manifest.end : null,
    dataReqs: before.length,
    ttfb: r.ttfb,
  };
}

function longTasksBefore(r) {
  const cd = cdOf(r);
  const lt = (r.longtasks || []).filter((l) => cd !== null && l.start < cd);
  const ph = phases(r);
  const inRender = ph && ph.dataArrived !== null ? lt.filter((l) => l.start + l.dur > ph.dataArrived) : [];
  return {
    n: lt.length,
    sum: lt.reduce((s, l) => s + Math.min(l.dur, cd - l.start), 0),
    max: lt.length ? Math.max(...lt.map((l) => l.dur)) : 0,
    nRender: inRender.length,
    maxRender: inRender.length ? Math.max(...inRender.map((l) => l.dur)) : 0,
  };
}

function busy(r, from, to) {
  if (!r.main || !r.main.tasks) return null;
  let s = 0;
  for (const [st, d] of r.main.tasks) {
    const a = Math.max(st, from);
    const b = Math.min(st + d, to);
    if (b > a) s += b - a;
  }
  return s;
}

// Edge locations answering the requests before content drawn: data address, and for the
// live site the site address too.
function edges(r, host) {
  const cd = cdOf(r);
  const set = new Set();
  for (const q of r.requests) {
    if (q.start === null || cd === null || q.start > cd || !q.cfRay || isIcon(q)) continue;
    if (q.host !== (host || DATA_HOST)) continue;
    set.add(q.cfRay.split("-").pop());
  }
  return [...set].sort();
}

const cell = (v, sc, m, p) => recs.filter((r) => r.variant === v && r.scenario === sc && r.mode === m && r.profile === p);
const NEAR = "SJC";
const nearOnly = (rs) => rs.filter((r) => {
  const e = edges(r);
  return e.length > 0 && e.every((x) => x === NEAR);
});

const gen = {};

// ---------- run inventory ----------
{
  const load = recs.filter((r) => !traced(r));
  const tr = recs.filter((r) => traced(r));
  const at = recs.map((r) => r.at).sort();
  const notDrawn = recs.filter((r) => cdOf(r) === null).length;
  const wrongYear = recs.filter((r) => r.scenario === "teams-2026" && r.firstTeamHref && !/\/2026$/.test(r.firstTeamHref)).length;
  const y27 = recs.filter((r) => r.scenario === "teams-2027" && r.firstTeamHref && !/\/2027$/.test(r.firstTeamHref)).length;
  const errs = recs.filter((r) => r.consoleErrors && r.consoleErrors.length).length;
  const tabs = {};
  for (const v of VARIANTS) tabs[v] = [...new Set(recs.filter((r) => baseVariant(r) === v && cdOf(r) !== null).map((r) => r.mountedTabBodies))].join(", ");
  const edgeCount = {};
  for (const r of load) {
    const e = edges(r).join("+") || "none";
    edgeCount[e] = (edgeCount[e] || 0) + 1;
  }
  const siteCount = {};
  for (const r of load.filter((x) => x.variant === "live")) {
    const e = edges(r, SITE_HOST).join("+") || "none";
    siteCount[e] = (siteCount[e] || 0) + 1;
  }
  const nearRuns = nearOnly(load).length;
  gen.inventory = [
    `- Records: ${load.length} load runs (no trace) and ${tr.length} traced runs, ${at.length ? pt(at[0]) : "–"} to ${at.length ? pt(at[at.length - 1]) : "–"}.`,
    `- Content drawn not seen: ${notDrawn} records. First team link of a different season than the address's: ${wrongYear} (\`teams-2026\`), ${y27} (\`teams-2027\`). Records with console errors: ${errs}.`,
    `- Tab bodies in the page after content drawn: ${VARIANTS.map((v) => `${v} ${tabs[v]}`).join("; ")}.`,
    `- Edge locations (\`cf-ray\`) answering the data address's requests before content drawn, runs by the set of locations: ${Object.entries(edgeCount).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(", ")} (of ${load.length} load runs; ${nearRuns} answered wholly from ${NEAR}). The site address's requests in the ${load.filter((x) => x.variant === "live").length} live runs: ${Object.entries(siteCount).sort((a, b) => b[1] - a[1]).map(([k, n]) => `${k} ${n}`).join(", ")}.`,
  ].join("\n");
}

// ---------- the main table: content drawn, render phase, busy ----------
function mainTable(sc) {
  const rows = [];
  for (const p of PROFS) for (const m of MODES) for (const v of VARIANTS) {
    const rs = cell(v, sc, m, p).filter((r) => cdOf(r) !== null);
    if (!rs.length) continue;
    const cds = rs.map(cdOf);
    const ph = rs.map(phases).filter(Boolean);
    const near = nearOnly(rs);
    const trs = cell(v + "-traced", sc, m, p).filter((r) => cdOf(r) !== null && r.main && r.main.tasks);
    const lt = rs.map(longTasksBefore);
    rows.push([
      p,
      m,
      v,
      String(rs.length),
      `${r0(median(cds))} (${r0(min(cds))} to ${r0(max(cds))})`,
      near.length && near.length < rs.length ? `${r0(median(near.map(cdOf)))} (${near.length})` : near.length === rs.length ? "all" : "none",
      `${r0(median(ph.map((x) => x.render)))} (${r0(min(ph.map((x) => x.render)))} to ${r0(max(ph.map((x) => x.render)))})`,
      r0(median(ph.map((x) => x.inflateParse))),
      `${r0(median(lt.map((x) => x.nRender)))} · ${r0(median(lt.map((x) => x.maxRender)))}`,
      trs.length ? `${r0(median(trs.map(cdOf)))} / ${r0(median(trs.map((r) => busy(r, 0, cdOf(r)))))} / ${r0(median(trs.map((r) => { const x = phases(r); return x && x.dataArrived !== null ? busy(r, x.dataArrived, x.cd) : null; })))} (${trs.length})` : "–",
    ]);
  }
  return table(
    ["profile", "load mode", "variant", "runs", "content drawn: median (fastest to slowest)", `content drawn, median of runs with data wholly from ${NEAR} (runs)`, "render phase: median (fastest to slowest)", "inflate and parse", "long tasks in render phase: count · longest (medians)", "traced runs: content drawn / busy to content drawn / busy in render phase (runs)"],
    rows
  );
}
gen.main2026 = mainTable("teams-2026");
gen.main2027 = mainTable("teams-2027");

// ---------- the split of the render phase ----------
const med = (v, sc, m, p, f) => median(cell(v, sc, m, p).map(phases).filter(Boolean).map(f));
const medBusyRender = (v, sc, m, p) =>
  median(cell(v + "-traced", sc, m, p).filter((r) => cdOf(r) !== null).map((r) => { const x = phases(r); return x && x.dataArrived !== null ? busy(r, x.dataArrived, x.cd) : null; }));
{
  const rows = [];
  for (const p of PROFS) for (const m of MODES) {
    const live = med("live", "teams-2026", m, p, (x) => x.render);
    const v0 = med("V0", "teams-2026", m, p, (x) => x.render);
    const v1 = med("V1", "teams-2026", m, p, (x) => x.render);
    const v2 = med("V2", "teams-2026", m, p, (x) => x.render);
    const ip = med("V2", "teams-2026", m, p, (x) => x.inflateParse);
    // The store write's synchronous part (the structured clone of IndexedDB put), V2.
    const idb = median(cell("V2", "teams-2026", m, p).map((r) => { const x = phases(r); return x ? (r.idb || []).filter((i) => i.at >= x.dataArrived && i.at <= r.cdDom).reduce((s, i) => s + i.syncMs, 0) : null; }));
    rows.push([p, m, r0(live), r0(v0), r0(v1), r0(v2), `${r0(v0 - v1)} (${Math.round((100 * (v0 - v1)) / v0)}%)`, r0(v1 - v2), `${r0(ip)} / ${r0(idb)}`, `${r0(medBusyRender("V0", "teams-2026", m, p))} / ${r0(medBusyRender("V1", "teams-2026", m, p))} / ${r0(medBusyRender("V2", "teams-2026", m, p))}`]);
  }
  // The report's 362 (repeat) and 451 (cold) ms split by the shares measured here.
  const share = (m) => {
    const v0 = med("V0", "teams-2026", m, "direct", (x) => x.render);
    const v1 = med("V1", "teams-2026", m, "direct", (x) => x.render);
    return (v0 - v1) / v0;
  };
  const sc = share("cold");
  const sr = share("repeat");
  gen.splitReport = `Applied to the report's figures (\`direct\`): of 451 ms cold, hidden tabs about ${r0(451 * sc)} ms and the visible tab with inflate, parse and store write about ${r0(451 * (1 - sc))} ms (share ${Math.round(100 * sc)}% hidden); of 362 ms repeat, about ${r0(362 * sr)} and ${r0(362 * (1 - sr))} ms (share ${Math.round(100 * sr)}%).`;
  gen.split = table(["profile", "load mode", "render phase live", "V0", "V1", "V2", "hidden tabs: V0 − V1 (share of V0)", "CSV and its extra render: V1 − V2", "within V2: inflate and parse / store write, synchronous part", "busy in render phase, traced: V0 / V1 / V2"], rows);
}

// ---------- V0 against the live site ----------
{
  const rows = [];
  for (const sc of SCS) for (const p of PROFS) for (const m of MODES) {
    const L = cell("live", sc, m, p);
    const Z = cell("V0", sc, m, p);
    const fl = (rs, f) => median(rs.map(phases).filter(Boolean).map(f));
    const lt = (rs) => median(rs.map((r) => longTasksBefore(r).sum));
    const ttfbL = median(L.map((r) => r.ttfb));
    const ttfbZ = median(Z.map((r) => r.ttfb));
    rows.push([sc, p, m, `${r0(median(L.map(cdOf)))} / ${r0(median(Z.map(cdOf)))}`, `${r0(ttfbL)} / ${r0(ttfbZ)}`, `${r0(fl(L, (x) => x.dataArrived))} / ${r0(fl(Z, (x) => x.dataArrived))}`, `${r0(fl(L, (x) => x.render))} / ${r0(fl(Z, (x) => x.render))}`, `${r0(lt(L))} / ${r0(lt(Z))}`]);
  }
  gen.sanity = table(["scenario", "profile", "load mode", "content drawn live / V0", "document first byte live / V0", "data arrived live / V0", "render phase live / V0", "long tasks before content drawn, summed, live / V0"], rows);
}

// ---------- network inputs measured on the live site ----------
function fileTimes(sc, m, re) {
  const rs = cell("live", sc, m, "direct");
  const out = { dur: [], wait: [], transfer: [], start: [] };
  for (const r of rs) {
    const q = r.requests.find((x) => re.test(x.url) && x.start !== null && x.end !== null);
    if (!q) continue;
    out.dur.push(q.end - q.start);
    if (q.sent !== null && q.firstByte !== null) {
      out.wait.push(q.firstByte - q.sent);
      out.transfer.push(q.end - q.firstByte);
    }
  }
  return out;
}
const F26 = /\/team_years\/2026\.[0-9a-f]+\.bin$/;
const F27T = /\/team_years\/2027\.limit=100\.metric=epa\.[0-9a-f]+\.bin$/;
const net = {
  coldFull: fileTimes("teams-2026", "cold", F26),
  rexFull: fileTimes("teams-2026", "repeat-expired", F26),
  coldTop27: fileTimes("teams-2027", "cold", F27T),
  rexTop27: fileTimes("teams-2027", "repeat-expired", F27T),
};
{
  const row = (name, t) => [name, String(t.dur.length), r0(median(t.dur)), r0(median(t.wait)), r0(median(t.transfer)), r0(max(t.dur))];
  gen.network = table(
    ["file, load mode (live site, `direct`)", "runs", "request start to end, median", "wait (sent to first byte), median", "transfer (first byte to end), median", "slowest"],
    [row("`team_years/2026` (624 KiB), cold", net.coldFull), row("`team_years/2026`, repeat-expired (from the HTTP cache)", net.rexFull), row("2027 top-100 file (11 KiB), cold", net.coldTop27), row("2027 top-100 file, repeat-expired (from the HTTP cache)", net.rexTop27)]
  );
}

// ---------- the derivation ----------
{
  // Inputs from the report's section 2.2 and its details (fixed, not measured here).
  const IN = { codeReady: [394, 432], indexAt: 400, ref: [160, 200], teamR: [16, 22], newConn: 128, W: 83, smallTransfer: [10, 30] };
  const R = (v, m) => med(v, "teams-2026", m, "direct", (x) => x.render);
  // Render from the stored copy on a repeat load: from the index's arrival (the only
  // request before content drawn) to content drawn.
  const Rstore = (v) => median(cell(v, "teams-2026", "repeat", "direct").map((r) => { const x = phases(r); return x && x.indexEnd !== null ? x.cd - x.indexEnd : null; }));
  // Change 1 as the report describes it renders the visible tab and builds the CSV on
  // click: V2.
  const best = "V2";
  const Rc = R(best, "cold");
  const Rx = R(best, "repeat-expired");
  const Rs = Rstore(best);
  const R3c = R("V3", "cold");
  const R3x = R("V3", "repeat-expired");
  const R3s = Rstore("V3");
  const fullCold = median(net.coldFull.dur);
  const fullOpen = median(net.rexFull.dur);
  const rng = (a, b) => `${r0(a)} to ${r0(b)}`;
  const add = (lo, hi, x) => [lo + x, hi + x];
  const L = [];
  L.push(`Measured render parts (medians, \`direct\`, local builds): ${best} (visible tab only, CSV on click: change 1 as section 2.3 describes it) render phase cold ${r0(Rc)} ms, repeat-expired ${r0(Rx)} ms, from the stored copy on \`repeat\` (index arrived to content drawn) ${r0(Rs)} ms; V3 cold ${r0(R3c)} ms, repeat-expired ${r0(R3x)} ms, from the stored copy ${r0(R3s)} ms. Measured on the live site: \`team_years/2026\` request start to end ${r0(fullCold)} ms cold (on the connection the index had opened); on \`repeat-expired\` it came from the browser's HTTP cache (${r0(fullOpen)} ms), so it is no network input.`);
  L.push("");
  const rows = [];
  // Cold.
  const ca = [Math.max(IN.codeReady[0], IN.indexAt) + fullCold + Rc, Math.max(IN.codeReady[1], IN.indexAt) + fullCold + Rc];
  const cb = [Math.max(IN.codeReady[0], IN.indexAt) + IN.W + IN.smallTransfer[0] + R3c, Math.max(IN.codeReady[1], IN.indexAt) + IN.W + IN.smallTransfer[1] + R3c];
  rows.push(["cold", `400..432 + ${r0(fullCold)} (the full file, live, cold) + ${r0(Rc)} = ${rng(...ca)}`, `400..432 + 83 + 10..30 + ${r0(R3c)} = ${rng(...cb)}`]);
  // Semi-warm and repeat with 2.4.1 (b): the team page reference less its render, plus
  // the render from the stored copy.
  const base = [IN.ref[0] - IN.teamR[1], IN.ref[1] - IN.teamR[0]];
  const sa = add(base[0], base[1], Rs);
  const sb = add(base[0], base[1], R3s);
  rows.push(["semi-warm and repeat, open connection (2.4.1 (b))", `(160..200 − 16..22) + ${r0(Rs)} = ${rng(...sa)}`, `(160..200 − 16..22) + ${r0(R3s)} = ${rng(...sb)}`]);
  rows.push(["semi-warm and repeat, new connection", `+ 128 = ${rng(sa[0] + IN.newConn, sa[1] + IN.newConn)}`, `+ 128 = ${rng(sb[0] + IN.newConn, sb[1] + IN.newConn)}`]);
  // In-site: one request on an open connection (the full file is not in the HTTP cache on
  // a first visit to the season; in the cold runs it went out on the connection the index
  // had opened, so its cold time is the open-connection time), then render.
  const ia = [fullCold + Rx, fullCold + Rx];
  const ib = [IN.W + IN.smallTransfer[0] + R3x, IN.W + IN.smallTransfer[1] + R3x];
  rows.push(["in-site (season chosen on the Teams page, index in memory)", `${r0(fullCold)} (the full file on the open connection, live) + ${r0(Rx)} = about ${r0(ia[0])}`, `83 + 10..30 + ${r0(R3x)} = ${rng(...ib)}`]);
  L.push(table(["load mode", "2.4.7 (a): no small first file, change 1 (render the visible tab)", "2.4.7 (b): a top-100 file for the season"], rows));
  gen.derived = L.join("\n");
  gen.derivedNums = JSON.stringify({ best, Rc, Rx, Rs, R3c, R3x, R3s, fullCold, fullOpen, ca, cb, sa, sb, ia, ib });
}

// ---------- write ----------
let doc = fs.readFileSync(RESULT, "utf8");
for (const [k, v] of Object.entries(gen)) {
  const re = new RegExp(`(<!-- gen:${k} -->)[\\s\\S]*?(<!-- /gen:${k} -->)`);
  if (re.test(doc)) doc = doc.replace(re, `$1\n${v}\n$2`);
}
fs.writeFileSync(RESULT, doc);
console.log(Object.keys(gen).map((k) => `${k}: ${gen[k].length} chars`).join("\n"));
console.log(gen.derivedNums);
