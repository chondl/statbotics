// Strand G, part 3: every figure of the section "Part 3: measured" in G-latency.md.
//   node harness/latency/part3-report.js > harness/latency/part3-report.txt
// Reads harness/latency/data/ (the real-latency runs; smoke runs numbered 90 and up are
// left out) and, read only, strand A's harness/data/ for the same scenarios and load modes.
const fs = require("fs");
const path = require("path");
const { REAL } = require("./run-real.js");
const SITE = "statbotics.popcornpenguins.com";
const DATAH = "data-statbotics.popcornpenguins.com";
const SCEN = ["home", "teams-2027", "team-254", "event-2026casnf", "match-2026casnf_qm1"];
const MODES = ["cold", "repeat"];
const K = { home: 4, "teams-2027": 5, "team-254": 7, "event-2026casnf": 5, "match-2026casnf_qm1": 4 }; // part 1, 1.7
const OURS = ["proxy-0", "real-50", "real-100"];
const DIRECT_RTT = 32; // C-delivery.md, median TCP connect

function load(dir, keep) {
  const out = [];
  for (const f of fs.readdirSync(dir)) {
    const m = f.match(/^(.+)__(cold|repeat|repeat-expired)__(.+)__r(\d+)\.json$/);
    if (m && keep(m[1], m[2], m[3], Number(m[4]))) out.push(JSON.parse(fs.readFileSync(path.join(dir, f), "utf8")));
  }
  return out;
}
const L = load(path.join(__dirname, "data"), (s, m, p, r) => r < 90 && SCEN.includes(s) && MODES.includes(m));
const A = load(path.join(__dirname, "..", "data"), (s, m, p) => SCEN.includes(s) && MODES.includes(m) && ["direct", "broadband", "phone"].includes(p));
const ALL = L.concat(A);

const sorted = (a) => [...a].sort((x, y) => x - y);
const med = (a) => {
  if (!a.length) return null;
  const s = sorted(a);
  const n = s.length;
  return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
};
const p90 = (a) => (a.length ? sorted(a)[Math.ceil(0.9 * a.length) - 1] : null);
const r0 = (v) => (v == null ? "-" : Math.round(v).toString());
const sgn = (v) => (v == null ? "-" : (v >= 0 ? "+" : "") + Math.round(v));
const cached = (x) => x.diskCache || x.memoryCache || x.prefetchCache;
const wait = (x) => (x.firstByte != null && x.sent != null ? x.firstByte - x.sent : null);
const newConn = (x) => x.connect != null && x.connect > 0;
const recs = (p, s, m) => ALL.filter((r) => r.profile === p && (!s || r.scenario === s) && (!m || r.mode === m));

// 1. Validation: medians per profile, measured minus A's direct, against the added amount.
const MET = [
  ["site TCP connect", "cold", (x) => x.host === SITE && x.type === "Document" && newConn(x), (x) => x.connect - (x.tls || 0)],
  ["site TLS", "cold", (x) => x.host === SITE && x.type === "Document" && newConn(x), (x) => x.tls],
  ["data TCP connect", "cold", (x) => x.host === DATAH && newConn(x), (x) => x.connect - (x.tls || 0)],
  ["data TLS", "cold", (x) => x.host === DATAH && newConn(x), (x) => x.tls],
  ["warm wait, data fetch", "cold", (x) => x.host === DATAH && x.type === "Fetch" && x.connectionReused && !cached(x) && x.status === 200, wait],
  ["warm wait, site script", "cold", (x) => x.host === SITE && x.type === "Script" && x.connectionReused && !cached(x) && x.status === 200, wait],
  ["warm wait, repeat document", "repeat", (x) => x.type === "Document" && x.host === SITE && !cached(x), wait],
  ["disk cache start->end", "repeat", (x) => x.diskCache && !x.memoryCache, (x) => x.end - x.start],
];
function vals(rs, mode, fl, val) {
  const a = [];
  for (const r of rs) if (r.mode === mode) for (const x of r.requests) if (fl(x)) {
    const v = val(x);
    if (v != null && isFinite(v)) a.push(v);
  }
  return a;
}
console.log("## validation: median ms (n); measured minus direct; asked");
console.log("| measure | direct | " + OURS.map((p) => `${p} (asked +${REAL[p].addRtt})`).join(" | ") + " |");
for (const [name, mode, fl, val] of MET) {
  const d = vals(recs("direct"), mode, fl, val);
  const md = med(d);
  const cells = OURS.map((p) => {
    const a = vals(recs(p), mode, fl, val);
    return `${r0(med(a))} (${a.length}), ${sgn(med(a) - md)}`;
  });
  console.log(`| ${name} | ${r0(md)} (${d.length}) | ${cells.join(" | ")} |`);
}
console.log("\n## validation against the proxy control: median minus proxy-0, ms");
for (const [name, mode, fl, val] of MET.slice(0, 7)) {
  const c = med(vals(recs("proxy-0"), mode, fl, val));
  console.log(`| ${name} | ` + ["real-50", "real-100"].map((p) => `${p}: ${sgn(med(vals(recs(p), mode, fl, val)) - c)} (asked +${REAL[p].addRtt})`).join(" | ") + " |");
}

// 2. Content drawn and shell drawn per scenario and load mode.
console.log("\n## content drawn (cd) and shell drawn (fcp): median / p90 ms (runs, runs with content drawn)");
const PROF = ["direct", "direct-now", "proxy-0", "real-50", "real-100", "broadband", "phone"];
console.log("| scenario | load mode | " + PROF.join(" | ") + " |");
for (const s of SCEN) for (const m of MODES) {
  const cells = PROF.map((p) => {
    const rs = recs(p, s, m);
    const cd = rs.filter((r) => r.cd != null).map((r) => r.cd);
    const fcp = rs.filter((r) => r.fcp != null).map((r) => r.fcp);
    return rs.length ? `cd ${r0(med(cd))} / ${r0(p90(cd))}, fcp ${r0(med(fcp))} / ${r0(p90(fcp))} (${rs.length}, ${cd.length})` : "-";
  });
  console.log(`| ${s} | ${m} | ${cells.join(" | ")} |`);
}

// 3. Proxy control against direct, and the measured rise against part 1's derivation.
console.log("\n## proxy-0 minus direct-now (same session) and minus strand A's direct, median content drawn and shell drawn, ms");
for (const s of SCEN) for (const m of MODES) {
  const f = (p, k) => med(recs(p, s, m).filter((r) => r[k] != null).map((r) => r[k]));
  console.log(`| ${s} | ${m} | vs direct-now: cd ${sgn(f("proxy-0", "cd") - f("direct-now", "cd"))}, fcp ${sgn(f("proxy-0", "fcp") - f("direct-now", "fcp"))} | vs direct: cd ${sgn(f("proxy-0", "cd") - f("direct", "cd"))}, fcp ${sgn(f("proxy-0", "fcp") - f("direct", "fcp"))} | direct-now minus direct: cd ${sgn(f("direct-now", "cd") - f("direct", "cd"))} |`);
}
console.log("\n## rise of median content drawn over proxy-0, measured against part 1's derivation, ms");
console.log("derivation: cold (4 + k) x added; repeat k x added (upper bound: cached levels add nothing)");
for (const s of SCEN) for (const m of MODES) {
  const c = med(recs("proxy-0", s, m).filter((r) => r.cd != null).map((r) => r.cd));
  const cells = ["real-50", "real-100"].map((p) => {
    const add = REAL[p].addRtt;
    const meas = med(recs(p, s, m).filter((r) => r.cd != null).map((r) => r.cd)) - c;
    const pred = (m === "cold" ? 4 + K[s] : K[s]) * add;
    return `${p}: measured ${sgn(meas)}, derived ${sgn(pred)}`;
  });
  console.log(`| ${s} (k=${K[s]}) | ${m} | ${cells.join(" | ")} |`);
}
const cdMed = (p, s, m) => med(recs(p, s, m).filter((r) => r.cd != null).map((r) => r.cd));
console.log("\n## the same rise summed over the five scenarios, against each zero-added baseline, ms");
for (const m of MODES) for (const base of ["proxy-0", "direct-now"]) {
  const cells = ["real-50", "real-100"].map((p) => {
    const add = REAL[p].addRtt;
    let meas = 0, pred = 0;
    for (const s of SCEN) {
      meas += cdMed(p, s, m) - cdMed(base, s, m);
      pred += (m === "cold" ? 4 + K[s] : K[s]) * add;
    }
    return `${p}: measured ${sgn(meas)}, derived ${sgn(pred)} (${Math.round((100 * meas) / pred)}%)`;
  });
  console.log(`| ${m} | over ${base} | ${cells.join(" | ")} |`);
}
console.log("\n## emulated against real, median content drawn summed over the five scenarios, cold, ms");
for (const [a, b] of [["broadband", "real-50"], ["direct", "direct-now"]]) {
  let sa = 0, sb = 0;
  for (const s of SCEN) {
    sa += cdMed(a, s, "cold");
    sb += cdMed(b, s, "cold");
  }
  console.log(`${b} minus ${a}: ${sgn(sb - sa)} (${a} ${r0(sa)}, ${b} ${r0(sb)}); per scenario ` + SCEN.map((s) => `${s} ${sgn(cdMed(b, s, "cold") - cdMed(a, s, "cold"))}`).join(", "));
}
console.log("\n## compact table: median content drawn, ms (7 runs per cell); cells over 250 ms marked *");
console.log("| scenario | cold: direct-now / real-50 / real-100 | repeat: direct-now / real-50 / real-100 |");
console.log("|---|---|---|");
for (const s of SCEN) {
  const cell = (m) => ["direct-now", "real-50", "real-100"].map((p) => {
    const v = cdMed(p, s, m);
    return r0(v) + (v > 250 ? "*" : "");
  }).join(" / ");
  console.log(`| ${s} | ${cell("cold")} | ${cell("repeat")} |`);
}
console.log("\n## real-100 against phone (emulated 150 ms, CPU 4x) and broadband, median content drawn, cold");
for (const s of SCEN) {
  const f = (p) => med(recs(p, s, "cold").filter((r) => r.cd != null).map((r) => r.cd));
  console.log(`| ${s} | direct ${r0(f("direct"))} | broadband ${r0(f("broadband"))} | real-50 ${r0(f("real-50"))} | real-100 ${r0(f("real-100"))} | phone ${r0(f("phone"))} |`);
}

// 4. Limits: protocols and edge locations seen, per profile.
console.log("\n## protocols of responses from the network to the site and data addresses, per profile");
for (const p of ["direct", "direct-now", ...OURS]) {
  const c = {};
  for (const r of recs(p)) for (const x of r.requests) if ((x.host === SITE || x.host === DATAH) && !cached(x) && x.protocol) c[x.protocol] = (c[x.protocol] || 0) + 1;
  console.log(`${p}: ${JSON.stringify(c)}`);
}
console.log("\n## edge location (cf-ray suffix) of the document, per profile (records)");
for (const p of ["direct", "direct-now", ...OURS]) {
  const c = {};
  for (const r of recs(p)) {
    const d = r.requests.find((x) => x.type === "Document" && x.host === SITE && x.cfRay);
    const k = d ? d.cfRay.split("-").pop() : "none";
    c[k] = (c[k] || 0) + 1;
  }
  console.log(`${p}: ${JSON.stringify(c)}`);
}
console.log("\n## edge location of data address responses, per profile (requests)");
for (const p of ["direct", "direct-now", ...OURS]) {
  const c = {};
  for (const r of recs(p)) for (const x of r.requests) if (x.host === DATAH && x.cfRay) {
    const k = x.cfRay.split("-").pop();
    c[k] = (c[k] || 0) + 1;
  }
  console.log(`${p}: ${JSON.stringify(c)}`);
}
console.log("\n## errors: records without content drawn, per profile");
for (const p of OURS) console.log(`${p}: ${recs(p).filter((r) => r.cd == null).length} of ${recs(p).length}; ` + recs(p).filter((r) => r.error).map((r) => r.scenario + " " + r.mode + " r" + r.run + ": " + r.error).slice(0, 5).join("; "));
console.log("\n## failed requests to the site and data addresses (loadingFailed), per profile");
for (const p of ["direct", "direct-now", ...OURS]) {
  let n = 0, f = 0;
  const kinds = {};
  for (const r of recs(p)) for (const x of r.requests) if (x.host === SITE || x.host === DATAH) {
    n++;
    if (x.failed) {
      f++;
      kinds[x.failed] = (kinds[x.failed] || 0) + 1;
    }
  }
  console.log(`${p}: ${f} of ${n} ${JSON.stringify(kinds)}`);
}
const times = L.map((r) => r.at).sort();
console.log(`\nruns from ${times[0]} to ${times[times.length - 1]} (UTC), ${L.length} records`);
