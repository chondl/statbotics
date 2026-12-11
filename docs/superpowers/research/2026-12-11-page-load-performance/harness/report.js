// Builds every figure of the result from data/*.json and writes it into the result file
// between <!-- gen:NAME --> and <!-- /gen:NAME --> markers. Nothing in those blocks is
// typed by hand.   node report.js [resultFile]
const fs = require("fs");
const path = require("path");
const { SCENARIOS, INSITE, ACTIONS } = require("./scenarios.js");

const DATA = path.join(__dirname, "data");
const RESULT = process.argv[2] || path.join(__dirname, "..", "orchestration", "results", "A-measurements.md");
const SITE_HOST = "statbotics.popcornpenguins.com";
const DATA_HOST = "data-statbotics.popcornpenguins.com";
const API_HOST = "api-statbotics.popcornpenguins.com";
const TARGET = 250;

const recs = fs
  .readdirSync(DATA)
  .filter((f) => f.endsWith(".json"))
  .map((f) => JSON.parse(fs.readFileSync(path.join(DATA, f), "utf8")));

// ---------- helpers ----------
const sorted = (a) => a.filter((v) => v !== null && v !== undefined && !Number.isNaN(v)).sort((x, y) => x - y);
function q(a, p) {
  const s = sorted(a);
  if (!s.length) return null;
  const i = Math.min(s.length - 1, Math.max(0, Math.ceil(p * s.length) - 1));
  return s[i];
}
function median(a) {
  const s = sorted(a);
  if (!s.length) return null;
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}
const r0 = (v) => (v === null || v === undefined ? "–" : String(Math.round(v)));
const r1 = (v) => (v === null || v === undefined ? "–" : (Math.round(v * 10) / 10).toFixed(1));
const kb = (v) => (v === null || v === undefined ? "–" : (v / 1024).toFixed(1));
const shortUrl = (u) =>
  u
    .replace("https://" + DATA_HOST, "data:")
    .replace("https://" + SITE_HOST, "site:")
    .replace(/^https:\/\//, "");
const table = (head, rows) =>
  ["| " + head.join(" | ") + " |", "|" + head.map(() => "---").join("|") + "|", ...rows.map((r) => "| " + r.join(" | ") + " |")].join("\n");
const pt = (iso) => {
  const d = new Date(iso);
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/Los_Angeles",
    weekday: "short",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).formatToParts(d);
  const g = (t) => parts.find((p) => p.type === t).value;
  return `${g("weekday")} ${g("month")}-${g("day")} ${g("hour")}:${g("minute")} PT`;
};

// Content drawn as reported: the end of the first frame after the predicate held, and
// never before First Contentful Paint (content cannot be on screen before it).
function cdOf(r) {
  if (!r.ok || r.cd === null || r.cd === undefined) return null;
  if (r.origin0 === 0 && r.fcp) return Math.max(r.cd, r.fcp);
  return r.cd;
}

const timing = recs.filter((r) => !String(r.mode).startsWith("trace-"));
const traces = recs.filter((r) => String(r.mode).startsWith("trace-"));
const cell = (sc, mode, prof) => timing.filter((r) => r.scenario === sc && r.mode === mode && r.profile === prof);

const LOAD_MODES = ["cold", "repeat", "repeat-expired"];
const PROFS = ["direct", "broadband", "phone"];
const addr = Object.fromEntries(SCENARIOS.map((s) => [s.id, s.path]));
const note = Object.fromEntries(SCENARIOS.map((s) => [s.id, s.note]));
for (const a of ACTIONS) {
  addr[a.id] = a.path + " (then: choose " + (a.act.team || a.act.text) + ")";
  note[a.id] = a.note;
}
const insiteIds = [];
for (const c of INSITE) {
  if (c.steps.length === 1) {
    insiteIds.push(c.id);
    addr[c.id] = `${c.from} → click ${c.steps[0].sel.replace(/^a\[href="(.*)"\]$/, "$1")}`;
  } else {
    let from = c.from;
    for (const st of c.steps) {
      const id = "insite-" + st.name;
      insiteIds.push(id);
      addr[id] = st.back ? "match page → history.back() to " + c.from : `${from} → click ${st.sel.replace(/^a\[href="(.*)"\]$/, "$1")}`;
      from = st.sel;
    }
  }
}

function statCell(rs) {
  const v = rs.map(cdOf);
  const ok = v.filter((x) => x !== null);
  if (!rs.length) return "";
  const m = median(ok);
  const p = q(ok, 0.9);
  const s = `${r0(m)} / ${r0(p)}`;
  const fails = rs.length - ok.length;
  const txt = m !== null && m > TARGET ? `**${s}**` : s;
  return txt + (fails ? ` (${fails} not drawn)` : "");
}

// ---------- phases ----------
function isData(r) {
  return r.host === DATA_HOST;
}
function phasesOf(rec) {
  const cd = cdOf(rec);
  if (cd === null || !rec.nav) return null;
  const reqs = rec.requests;
  const tDoc = rec.nav.responseEnd;
  const data = reqs.filter((r) => isData(r) && r.start !== null);
  const firstData = data.length ? Math.min(...data.map((r) => r.start)) : null;
  const scripts = reqs.filter((r) => r.type === "Script" && r.host === SITE_HOST && r.initiator === "parser" && r.end !== null);
  const tScripts = scripts.length ? Math.max(...scripts.map((r) => r.end)) : tDoc;
  const cdDom = rec.cdDom;
  const manifest = data.find((r) => /\/manifest\.bin$/.test(r.url));
  const firstDone = data.filter((r) => r.end !== null).sort((a, b) => a.start - b.start)[0];
  const tIndex = manifest && manifest.end !== null && manifest.end <= cdDom ? manifest.end : firstDone ? firstDone.end : null;
  // The team icon files (icons/…) are left out: content drawn does not wait for them.
  const before = data.filter((r) => r.end !== null && r.end <= cdDom && !/\/icons\//.test(r.url));
  const tData = before.length ? Math.max(...before.map((r) => r.end)) : null;
  const parsed = (rec.bins || []).filter((b) => b.parseStart !== null && b.parseStart <= cdDom).map((b) => b.parseStart + b.parseMs);
  const tParsed = parsed.length ? Math.max(...parsed) : null;
  const marks = [
    ["document", tDoc],
    ["scripts download", tScripts],
    ["evaluate and hydrate", firstData !== null && firstData <= cdDom ? firstData : null],
    ["index", tIndex],
    ["data files", tData],
    ["inflate and parse", tParsed],
    ["render", cd],
  ];
  const out = {};
  let prev = 0;
  for (const [name, t] of marks) {
    const at = t === null ? prev : Math.max(prev, Math.min(t, cd));
    out[name] = at - prev;
    prev = at;
  }
  out.total = cd;
  const lv = dataLevels(rec);
  out.levels = Math.max(0, ...Object.values(lv));
  out.dataArrived = tData;
  out.dataReqCount = before.length;
  return out;
}
const PHASES = ["document", "scripts download", "evaluate and hydrate", "index", "data files", "inflate and parse", "render"];

// Levels of the data part of the request chain, inferred from timing: a data request is
// one level deeper than the data request that finished last before it started; the
// first ones (no data request finished before them) are level 1.
function dataLevels(rec) {
  const data = rec.requests.filter((r) => isData(r) && r.start !== null && r.start <= rec.cdDom);
  const level = {};
  for (const r of data.sort((a, b) => a.start - b.start)) {
    const prior = data.filter((p) => p !== r && p.end !== null && p.end <= r.start + 0.5);
    if (prior.length) {
      const p = prior.sort((a, b) => b.end - a.end)[0];
      level[r.url] = (level[p.url] || 1) + 1;
    } else level[r.url] = 1;
  }
  return level;
}

// ---------- request chain ----------
function chainTable(rec) {
  const cd = cdOf(rec);
  const reqs = rec.requests.filter((r) => r.start !== null && r.start <= rec.cdDom && (r.host === SITE_HOST || r.host === DATA_HOST) && !(r.type === "Other" && r.decoded === 0 && r.host === SITE_HOST));
  const bins = rec.bins || [];
  const rows = [];
  const level = {};
  const scriptsParser = reqs.filter((r) => r.type === "Script" && r.initiator === "parser");
  const scriptsEnd = scriptsParser.length ? Math.max(...scriptsParser.map((r) => r.end || 0)) : 0;
  let n = 0;
  // The scripts and stylesheet named in the HTML are one row.
  const fromHtml = reqs.filter((r) => r.initiator === "parser" && (r.type === "Script" || r.type === "Stylesheet") && r.host === SITE_HOST);
  let htmlRowDone = false;
  for (const r of reqs) {
    if (fromHtml.includes(r)) {
      if (htmlRowDone) continue;
      htmlRowDone = true;
      n++;
      const caches = [...new Set(fromHtml.map((x) => (x.memoryCache ? "memory" : x.diskCache ? "disk" : "network") + (x.cf ? ", " + x.cf : "")))].join("; ");
      rows.push([
        String(n),
        `${fromHtml.length} scripts and stylesheet named in the HTML (\`_next/static/…\`)`,
        "",
        kb(fromHtml.reduce((a, x) => a + (x.encoded || 0), 0)),
        kb(fromHtml.reduce((a, x) => a + (x.decoded || 0), 0)),
        r0(Math.min(...fromHtml.map((x) => x.start))),
        r0(Math.min(...fromHtml.map((x) => x.firstByte ?? Infinity))) + "–" + r0(Math.max(...fromHtml.map((x) => x.firstByte ?? 0))),
        r0(Math.max(...fromHtml.map((x) => x.end ?? 0))),
        "",
        "document (HTML)",
        caches,
      ]);
      continue;
    }
    n++;
    let waited = "";
    if (r.type === "Document") waited = "navigation";
    else if (r.initiator === "parser") waited = "document (HTML)";
    else if (isData(r)) {
      // Inferred from timing: the data file (or, for the first, the page's scripts)
      // that finished last before this request started.
      const prior = reqs.filter((p) => p !== r && isData(p) && p.end !== null && p.end <= r.start + 0.5);
      if (prior.length) {
        const p = prior.sort((a, b) => b.end - a.end)[0];
        waited = shortUrl(p.url).replace(/\.[0-9a-f]{12}\.bin$/, ".bin") + " (+" + r0(r.start - p.end) + " ms)";
        level[r.url] = (level[p.url] || 1) + 1;
      } else {
        waited = scriptsParser.length
          ? "scripts evaluated (+" + r0(r.start - scriptsEnd) + " ms after last script arrived)"
          : "the page's code after the move";
        level[r.url] = 1;
      }
    } else waited = r.initiatorUrl ? "script " + r.initiatorUrl.split("/").pop().slice(0, 30) : r.initiator || "";
    const b = isData(r) ? bins.find((x) => r.url.endsWith(x.url)) : null;
    const cache = r.memoryCache ? "memory" : r.diskCache ? "disk" : r.prefetchCache ? "prefetch" : "network";
    rows.push([
      String(n),
      "`" + shortUrl(r.url).replace(/_next\/static\/chunks\//, "chunks/").slice(0, 70) + "`",
      isData(r) ? String(level[r.url]) : "",
      kb(r.encoded),
      kb(r.decoded),
      r0(r.start),
      r0(r.firstByte),
      r0(r.end),
      b ? r1(b.inflateMs) + " + " + r1(b.parseMs) : "",
      waited,
      cache + (r.cf ? ", " + r.cf : ""),
    ]);
  }
  return {
    cd,
    text: table(["#", "request", "data level", "wire KiB", "decoded KiB", "start ms", "first byte ms", "end ms", "inflate + parse ms", "waited for (inferred)", "cache, cf-cache-status"], rows),
  };
}

function medianRun(rs) {
  const ok = rs.filter((r) => cdOf(r) !== null).sort((a, b) => cdOf(a) - cdOf(b));
  if (!ok.length) return null;
  return ok[Math.floor((ok.length - 1) / 2)];
}

// ---------- sections ----------
const gen = {};

// Summary.
{
  const head = ["scenario", "address"];
  for (const m of LOAD_MODES) for (const p of PROFS) head.push(`${m} ${p}`);
  const rows = [];
  for (const s of SCENARIOS) {
    const row = [s.id, "`" + s.path + "`"];
    for (const m of LOAD_MODES) for (const p of PROFS) row.push(statCell(cell(s.id, m, p)) || "not run");
    rows.push(row);
  }
  let out = table(head, rows);
  const rows2 = [];
  for (const id of insiteIds.concat(ACTIONS.map((a) => a.id))) {
    const mode = id.startsWith("insite") ? "in-site" : "action";
    rows2.push([id, addr[id], statCell(cell(id, mode, "direct")) || "not run", statCell(cell(id, mode, "broadband")) || "not run"]);
  }
  out += "\n\nIn-site moves and in-page actions, timed from the click (or `history.back()`) to content drawn on the target:\n\n" + table(["scenario", "move", "direct", "broadband"], rows2);
  gen.summary = out;
}

// Spread.
{
  const rows = [];
  const ids = SCENARIOS.map((s) => s.id).concat(insiteIds, ACTIONS.map((a) => a.id));
  for (const id of ids) {
    for (const m of LOAD_MODES.concat(["in-site", "action"])) {
      for (const p of PROFS) {
        const rs = cell(id, m, p);
        if (!rs.length) continue;
        const v = rs.map(cdOf).filter((x) => x !== null);
        const over = v.filter((x) => x > TARGET).length;
        rows.push([
          id,
          m,
          p,
          String(rs.length),
          String(rs.length - v.length),
          r0(q(v, 0)),
          r0(median(v)),
          r0(q(v, 0.9)),
          r0(q(v, 1)),
          `${over} of ${v.length}`,
          r0(median(rs.map((r) => r.ttfb))),
          r0(median(rs.map((r) => r.fcp))),
          r0(median(rs.map((r) => r.lcp))),
        ]);
      }
    }
  }
  gen.spread = table(["scenario", "load mode", "network profile", "runs", "not drawn", "min", "median", "p90", "max", "runs over 250 ms", "TTFB median", "shell drawn (FCP) median", "LCP median"], rows);
}

// Phases.
{
  const parts = [];
  for (const s of SCENARIOS.filter((x) => x.focus)) {
    const rows = [];
    for (const p of PROFS) {
      const ph = cell(s.id, "cold", p).map(phasesOf).filter(Boolean);
      if (!ph.length) continue;
      const med = {};
      for (const k of PHASES) med[k] = median(ph.map((x) => x[k]));
      const largest = PHASES.slice().sort((a, b) => med[b] - med[a])[0];
      rows.push([p, String(ph.length), ...PHASES.map((k) => r0(med[k])), r0(median(ph.map((x) => x.total))), r1(median(ph.map((x) => x.levels))), largest]);
    }
    parts.push(`**${s.id}** (\`${s.path}\`), load mode cold, median of each phase over the runs (ms):\n\n` + table(["network profile", "runs", ...PHASES, "content drawn (median)", "data levels (median)", "largest phase"], rows));
  }
  gen.phases = parts.join("\n\n");
}

// Chains.
{
  const parts = [];
  const chainList = SCENARIOS.filter((x) => x.focus)
    .map((s) => [s.id, "cold"])
    .concat(insiteIds.map((id) => [id, "in-site"]));
  for (const [id, mode] of chainList) {
    for (const p of [process.env.CHAIN_PROFILE || "broadband"]) {
      const rec = medianRun(cell(id, mode, p));
      if (!rec) continue;
      const c = chainTable(rec);
      const third = rec.requests.filter((r) => r.start !== null && r.start <= rec.cdDom && r.host !== SITE_HOST && r.host !== DATA_HOST);
      const hosts = [...new Set(third.map((r) => r.host || "`blob:`/`data:` addresses"))].join(", ");
      const from = mode === "cold" ? "navigation start" : "the click (`" + addr[id] + "`)";
      parts.push(
        `**${id}**: the median ${mode} run on ${p} (run ${rec.run}, content drawn at ${r0(c.cd)} ms; predicate held at ${r0(rec.cdDom)} ms). Requests to the site and the data address that started before the predicate held; times in ms from ${from}.\n\n` +
          c.text +
          `\n\nOther hosts contacted before content drawn in this run: ${third.length ? third.length + " requests to " + hosts : "none"}.`
      );
    }
  }
  gen.chains = parts.join("\n\n");
}

// Data arrived versus content drawn (the "JavaScript removed" view).
{
  const rows = [];
  for (const s of SCENARIOS.filter((x) => x.focus)) {
    for (const m of LOAD_MODES) {
      for (const p of PROFS) {
        const ph = cell(s.id, m, p).map(phasesOf).filter(Boolean);
        if (!ph.length) continue;
        const arrived = median(ph.map((x) => x.dataArrived));
        const drawn = median(ph.map((x) => x.total));
        rows.push([s.id, m, p, String(ph.length), r0(arrived), r0(drawn), r0(median(ph.map((x) => (x.dataArrived === null ? null : x.total - x.dataArrived)))), r0(median(ph.map((x) => x.dataReqCount)))]);
      }
    }
  }
  gen.network_vs_script = table(["scenario", "load mode", "network profile", "runs", "last data file arrived (median ms)", "content drawn (median ms)", "content drawn minus data arrived (median ms)", "data files read before content drawn (median count)"], rows);
}

// Long tasks and long animation frames before content drawn.
{
  const rows = [];
  const srcs = {};
  for (const s of SCENARIOS.filter((x) => x.focus)) {
    for (const p of PROFS) {
      const rs = cell(s.id, "cold", p).filter((r) => cdOf(r) !== null);
      if (!rs.length) continue;
      const counts = rs.map((r) => r.longtasks.filter((l) => l.start < r.cdDom).length);
      const totals = rs.map((r) => r.longtasks.filter((l) => l.start < r.cdDom).reduce((a, l) => a + l.dur, 0));
      const maxs = rs.map((r) => Math.max(0, ...r.longtasks.filter((l) => l.start < r.cdDom).map((l) => l.dur)));
      rows.push([s.id, p, String(rs.length), r1(median(counts)), r0(median(totals)), r0(median(maxs)), r0(q(maxs, 1))]);
      for (const r of rs) {
        for (const f of r.loaf.filter((l) => l.start < r.cdDom)) {
          for (const sc of f.scripts) {
            const k = `${p}|${(sc.src || "(inline or unknown)").split("/").pop()}|${sc.type}`;
            srcs[k] = srcs[k] || { ms: 0, runs: new Set() };
            srcs[k].ms += sc.dur;
          }
        }
      }
    }
  }
  let out = table(["scenario", "network profile", "runs", "long tasks before content drawn (median count)", "their total (median ms)", "longest (median ms)", "longest (max ms)"], rows);
  const top = Object.entries(srcs)
    .sort((a, b) => b[1].ms - a[1].ms)
    .slice(0, 15)
    .map(([k, v]) => {
      const [p, src, type] = k.split("|");
      return [p, "`" + src + "`", type, r0(v.ms)];
    });
  out += "\n\nScripts named by the Long Animation Frames API in frames over 50 ms before content drawn, summed over all cold runs of the focus scenarios (attribution is to the script file that the frame's work entered through):\n\n" + table(["network profile", "script", "entry kind", "total ms over all runs"], top);
  gen.longtasks = out;
}

// Trace breakdown.
{
  const rows = [];
  for (const s of SCENARIOS.filter((x) => x.focus)) {
    for (const p of ["direct", "phone"]) {
      for (const m of ["trace-cold", "trace-repeat"]) {
        const ts = traces.filter((r) => r.scenario === s.id && r.profile === p && r.mode === m && r.trace && !r.trace.error).map((r) => r.trace);
        if (!ts.length) continue;
        const md = (k) => r0(median(ts.map((t) => t[k])));
        rows.push([s.id, m.replace("trace-", ""), p, String(ts.length), md("windowMs"), md("busyMs"), md("scriptMs"), md("compileMs"), md("gcMs"), r0(median(ts.map((t) => t.styleMs + t.layoutMs))), md("paintMs"), md("parseHTMLMs"), md("otherMs"), md("idleMs")]);
      }
    }
  }
  gen.trace = table(["scenario", "load mode", "network profile", "runs", "navigation to content drawn", "main thread busy", "script", "compile", "garbage collection", "style and layout", "paint", "HTML parse", "other", "main thread idle"], rows);
}

// Inflate and parse per file.
{
  const by = {};
  for (const r of timing.filter((x) => x.mode === "cold")) {
    for (const b of r.bins || []) {
      const k = b.url.replace(/\.[0-9a-f]{12}\.bin$/, ".{hash}.bin");
      const key = r.profile + "|" + k;
      by[key] = by[key] || { inflate: [], parse: [], bytes: [] };
      by[key].inflate.push(b.inflateMs);
      by[key].parse.push(b.parseMs);
      by[key].bytes.push(b.bytes);
    }
  }
  const rows = Object.entries(by)
    .filter(([k, v]) => v.bytes.length >= 3)
    .sort((a, b) => median(b[1].bytes) - median(a[1].bytes))
    .filter(([k]) => !k.startsWith("broadband"))
    .map(([k, v]) => {
      const [p, u] = k.split("|");
      return ["`" + u + "`", p, String(v.bytes.length), kb(median(v.bytes)), r1(median(v.inflate)), r1(q(v.inflate, 0.9)), r1(median(v.parse)), r1(q(v.parse, 0.9))];
    });
  gen.bins = table(["file", "network profile", "reads", "inflated size KiB", "inflate median ms", "inflate p90 ms", "JSON.parse median ms", "JSON.parse p90 ms"], rows);
}

// Connections per origin.
{
  const rows = [];
  for (const p of PROFS) {
    const by = {};
    for (const r of timing.filter((x) => x.mode === "cold" && x.profile === p && x.origin0 === 0)) {
      const seen = new Set();
      for (const q1 of r.requests) {
        if (seen.has(q1.host) || q1.connect === null) continue;
        seen.add(q1.host);
        by[q1.host] = by[q1.host] || { dns: [], connect: [], tls: [], n: 0 };
        by[q1.host].dns.push(q1.dns);
        by[q1.host].connect.push(q1.connect);
        by[q1.host].tls.push(q1.tls);
        by[q1.host].n++;
      }
    }
    for (const h of [SITE_HOST, DATA_HOST, "static.cloudflareinsights.com", "www.googletagmanager.com", "www.thebluealliance.com"]) {
      const v = by[h];
      if (!v) continue;
      rows.push([h, p, String(v.n), r0(median(v.dns)), r0(median(v.connect)), r0(median(v.tls)), r0(q(v.connect, 0.9))]);
    }
  }
  const colos = {};
  for (const r of timing) for (const x of r.requests) if (x.cfRay && (x.host === SITE_HOST || x.host === DATA_HOST)) colos[x.cfRay.split("-").pop()] = (colos[x.cfRay.split("-").pop()] || 0) + 1;
  // Wait per data centre: request sent to first byte, network responses on `direct`.
  const wait = {};
  for (const r of timing.filter((x) => x.profile === "direct"))
    for (const x of r.requests)
      if (x.cfRay && x.sent !== null && x.firstByte !== null && !x.memoryCache && !x.diskCache && !x.prefetchCache && (x.host === SITE_HOST || x.host === DATA_HOST)) {
        const k = x.cfRay.split("-").pop() + "|" + (x.host === SITE_HOST ? "site address" : "data address");
        wait[k] = wait[k] || [];
        wait[k].push(x.firstByte - x.sent);
      }
  const docColo = {};
  for (const r of timing.filter((x) => x.profile === "direct" && x.mode === "cold" && x.focus && x.origin0 === 0)) {
    const d = r.requests.find((x) => x.type === "Document" && x.host === SITE_HOST);
    const m = r.requests.find((x) => x.host === DATA_HOST && /\/manifest\.bin$/.test(x.url));
    if (!d || !d.cfRay || !m || !m.cfRay) continue;
    const k = d.cfRay.split("-").pop() + " / " + m.cfRay.split("-").pop();
    docColo[k] = docColo[k] || [];
    docColo[k].push(cdOf(r));
  }
  const waitTable = table(
    ["data centre", "address", "responses", "request sent to first byte, median ms", "p90 ms"],
    Object.entries(wait)
      .sort()
      .map(([k, v]) => [...k.split("|"), String(v.length), r0(median(v)), r0(q(v, 0.9))])
  );
  const coloTable = table(
    ["data centre of the document / of manifest.bin", "cold runs", "content drawn median ms"],
    Object.entries(docColo)
      .sort((a, b) => b[1].length - a[1].length)
      .map(([k, v]) => [k, String(v.length), r0(median(v))])
  );
  gen.connections =
    table(["origin", "network profile", "cold runs", "DNS median ms", "TCP+TLS connect median ms", "of which TLS median ms", "connect p90 ms"], rows) +
    "\n\nCloudflare data centre (`cf-ray` suffix) of the responses from the site address and the data address, all runs: " +
    Object.entries(colos)
      .map(([k, v]) => `${k} ${v}`)
      .join(", ") +
    ".\n\nTime from request sent to first byte by data centre, network profile `direct`, responses that came over the network (all load modes):\n\n" +
    waitTable +
    "\n\nContent drawn by the pair of data centres that answered the document and `manifest.bin`, focus scenarios, load mode cold, network profile `direct` (scenarios mixed, so only a rough comparison):\n\n" +
    coloTable;
}

// Observations.
{
  const lines = [];
  // Hosts.
  const hostRuns = {};
  for (const r of timing) {
    for (const h of new Set(r.requests.map((x) => x.host))) {
      hostRuns[h] = hostRuns[h] || new Set();
      hostRuns[h].add(r.scenario);
    }
  }
  lines.push(
    "Hosts contacted, with the scenarios that contacted them (any time in the run, not only before content drawn):\n\n" +
      table(
        ["host", "scenarios"],
        Object.entries(hostRuns)
          .sort((a, b) => b[1].size - a[1].size)
          .map(([h, s]) => [h || "(no host: `blob:` and `data:` addresses)", s.size > 8 ? s.size + " scenarios" : [...s].join(", ")])
      )
  );
  // Failed and non-2xx.
  const fails = {};
  for (const r of timing)
    for (const x of r.requests)
      if (x.failed || (x.status && x.status >= 400)) {
        const k = `${shortUrl(x.url).slice(0, 90)} | ${x.status} | ${x.failed || ""}`;
        fails[k] = fails[k] || new Set();
        fails[k].add(r.scenario);
      }
  lines.push(
    "Failed requests and answers of 400 or more:\n\n" +
      (Object.keys(fails).length
        ? table(["request", "status", "error", "scenarios"], Object.entries(fails).map(([k, s]) => [...k.split(" | ").map((x, i) => (i === 0 ? "`" + x + "`" : x)), [...s].slice(0, 6).join(", ") + (s.size > 6 ? " …" : "")]))
        : "none")
  );
  // Fetched twice over the network before content drawn.
  const twice = {};
  for (const r of timing.filter((x) => x.origin0 === 0)) {
    const c = {};
    for (const x of r.requests)
      if (x.start !== null && x.start <= r.cdDom && !x.memoryCache && !x.diskCache && !x.prefetchCache && x.encoded > 0 && (x.host === DATA_HOST || x.host === SITE_HOST)) c[x.url] = (c[x.url] || 0) + 1;
    for (const [u, n] of Object.entries(c))
      if (n > 1) {
        const k = shortUrl(u).replace(/\.[0-9a-f]{12}\.bin$/, ".{hash}.bin");
        twice[k] = twice[k] || new Set();
        twice[k].add(r.scenario + " " + r.mode);
      }
  }
  lines.push(
    "The same address fetched over the network more than once in one run before content drawn (site and data address only):\n\n" +
      (Object.keys(twice).length ? table(["address", "in"], Object.entries(twice).map(([k, s]) => ["`" + k + "`", [...s].slice(0, 6).join(", ") + (s.size > 6 ? ` … (${s.size})` : "")])) : "none")
  );
  // cf-cache-status.
  const cf = {};
  for (const r of timing)
    for (const x of r.requests)
      if ((x.host === DATA_HOST || x.host === SITE_HOST) && !x.memoryCache && !x.diskCache && !x.prefetchCache && x.status) {
        const kind = x.host === SITE_HOST ? (x.type === "Document" ? "site, documents" : "site, other files") : /manifest\.bin$|home\/live\.bin$/.test(x.url) ? "data, manifest.bin and home/live.bin" : "data, other files";
        const k = kind + "|" + (x.cf || "(none)");
        cf[k] = (cf[k] || 0) + 1;
      }
  lines.push("`cf-cache-status` of responses that came over the network, all runs:\n\n" + table(["files", "cf-cache-status", "responses"], Object.entries(cf).sort().map(([k, v]) => [...k.split("|"), String(v)])));
  // Data files read by each focus scenario (cold, direct), with sizes; icons total.
  const rows = [];
  for (const s of SCENARIOS) {
    const rs = cell(s.id, "cold", "direct");
    if (!rs.length) continue;
    const icons = rs.map((r) => r.requests.filter((x) => x.host === DATA_HOST && /\/icons\//.test(x.url)).reduce((a, x) => a + (x.encoded || 0), 0));
    const dataAll = rs.map((r) => r.requests.filter((x) => x.host === DATA_HOST).reduce((a, x) => a + (x.encoded || 0), 0));
    const dataBefore = rs.map((r) => r.requests.filter((x) => x.host === DATA_HOST && x.end !== null && x.end <= r.cdDom).reduce((a, x) => a + (x.encoded || 0), 0));
    const totalAll = rs.map((r) => r.requests.reduce((a, x) => a + (x.encoded || 0), 0));
    rows.push([s.id, kb(median(dataBefore)), kb(median(dataAll)), kb(median(icons)), kb(median(totalAll))]);
  }
  lines.push(
    "Bytes over the wire per scenario, load mode cold, network profile direct (medians; the run continues 1.5 s after content drawn, so \"whole run\" is what a visitor's browser fetched in that time, including the next pages' prefetched scripts):\n\n" +
      table(["scenario", "data address, before content drawn KiB", "data address, whole run KiB", "of which icons/ KiB", "all hosts, whole run KiB"], rows)
  );
  // Simulation worker.
  const sim = [];
  for (const p of PROFS) {
    for (const id of ["event-2026casnf-simulation", "event-2026casnf"]) {
      const rs = cell(id, "cold", p);
      if (!rs.length) continue;
      const created = rs.map((r) => (r.worker.find((w) => w.ev === "create") || {}).at ?? null);
      const lastPaint = rs.map((r) => {
        const m = r.worker.filter((w) => w.ev === "msg");
        return m.length ? m[m.length - 1].paintAt : null;
      });
      const nmsg = rs.map((r) => r.worker.filter((w) => w.ev === "msg").length);
      sim.push([id, p, String(rs.length), r0(median(rs.map(cdOf))), r0(median(created)), r0(median(lastPaint)), r0(q(lastPaint, 0.9)), r1(median(nmsg)), String(rs[0].worker.filter((w) => w.ev === "create").length)]);
    }
  }
  lines.push(
    "Web Workers on the event page (load mode cold; times from navigation start; the last worker result is timed to the end of the next frame):\n\n" +
      table(["scenario", "network profile", "runs", "content drawn median ms", "first worker created median ms", "frame after last worker result median ms", "p90 ms", "worker results (median count)", "workers created"], sim)
  );
  // IndexedDB put cost.
  const idb = [];
  for (const s of SCENARIOS.filter((x) => x.focus)) {
    for (const p of ["direct", "phone"]) {
      const rs = cell(s.id, "cold", p);
      if (!rs.length) continue;
      const tot = rs.map((r) => r.idb.filter((i) => i.at <= r.cdDom).reduce((a, i) => a + i.syncMs, 0));
      const mx = rs.map((r) => Math.max(0, ...r.idb.filter((i) => i.at <= r.cdDom).map((i) => i.syncMs)));
      idb.push([s.id, p, r1(median(tot)), r1(median(mx))]);
    }
  }
  lines.push("Synchronous cost of IndexedDB `put` calls (the structured clone of the parsed data) before content drawn, load mode cold:\n\n" + table(["scenario", "network profile", "total median ms", "largest single put median ms"], idb));
  // manifest.bin, fetched with cache: "no-cache" on every page load.
  const man = [];
  for (const m of LOAD_MODES) {
    for (const p of PROFS) {
      const rs = timing.filter((r) => r.focus && r.mode === m && r.profile === p && r.origin0 === 0);
      const reqs = rs.map((r) => r.requests.find((x) => x.host === DATA_HOST && /\/manifest\.bin$/.test(x.url))).filter(Boolean);
      if (!reqs.length) continue;
      const dur = reqs.map((x) => (x.end !== null ? x.end - x.start : null));
      const fresh = reqs.filter((x) => x.connect !== null);
      const durWarm = reqs.filter((x) => x.connect === null).map((x) => (x.end !== null ? x.end - x.start : null));
      const statuses = [...new Set(reqs.map((x) => (x.encoded !== null && x.encoded < 1000 ? "304 (revalidated copy)" : "200 with body")))].join(", ");
      man.push([m, p, String(reqs.length), r0(median(dur)), r0(q(dur, 0.9)), `${fresh.length} of ${reqs.length}`, r0(median(durWarm)), statuses]);
    }
  }
  lines.push(
    "`manifest.bin` (fetched with `cache: \"no-cache\"`), all focus scenarios, from request start to its end:\n\n" +
      table(["load mode", "network profile", "requests", "duration median ms", "duration p90 ms", "on a new connection", "duration on a reused connection median ms", "answers"], man)
  );
  // Console errors.
  const ce = {};
  for (const r of timing) for (const e of r.consoleErrors || []) {
    const k = e.replace(/\d{3,}/g, "N").slice(0, 120);
    ce[k] = ce[k] || new Set();
    ce[k].add(r.scenario);
  }
  lines.push("Console errors seen:\n\n" + (Object.keys(ce).length ? table(["message", "scenarios"], Object.entries(ce).map(([k, s]) => ["`" + k.replace(/\|/g, "/").replace(/`/g, "'") + "`", [...s].slice(0, 5).join(", ") + (s.size > 5 ? " …" : "")])) : "none"));
  gen.observations = lines.join("\n\n");
}

// Runs.
{
  const ats = recs.map((r) => r.at).sort();
  const byMode = {};
  for (const r of recs) byMode[r.mode] = (byMode[r.mode] || 0) + 1;
  gen.runs =
    `${recs.length} records (one per navigation, move or action) from ${pt(ats[0])} to ${pt(ats[ats.length - 1])}: ` +
    Object.entries(byMode)
      .map(([k, v]) => `${k} ${v}`)
      .join(", ") +
    `. Records where content drawn was not seen: ${timing.filter((r) => cdOf(r) === null).length}.`;
}

// ---------- write ----------
let doc = fs.readFileSync(RESULT, "utf8");
for (const [name, body] of Object.entries(gen)) {
  const re = new RegExp(`(<!-- gen:${name} -->)[\\s\\S]*?(<!-- /gen:${name} -->)`);
  if (!re.test(doc)) {
    console.error("marker missing: " + name);
    continue;
  }
  doc = doc.replace(re, (m, a, b) => `${a}\n\n${body}\n\n${b}`);
}
fs.writeFileSync(RESULT, doc);
console.log("wrote", RESULT, "sections:", Object.keys(gen).join(", "));
