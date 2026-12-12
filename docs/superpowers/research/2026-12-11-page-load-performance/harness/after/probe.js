// Predicate check for the shipped build (not part of the measurement): loads each scenario
// cold with the harness's init script, and prints what the main column held at the moment
// the content-drawn predicate first held, against what it holds 3 s later.
//   node harness/after/probe.js <scenario ids|focus|rest|all> [cold|repeat]
const fs = require("fs");
const path = require("path");
const { chromium } = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
const { SCENARIOS } = require("../scenarios.js");
const SITE = "https://statbotics.popcornpenguins.com";
const EXE = process.env.HOME + "/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome";
const INIT = fs.readFileSync(path.join(__dirname, "..", "initscript.js"), "utf8");
// Snapshot of the main column, taken inside the MutationObserver callback that first sees
// the predicate hold (the init script sets cdDom there; this observer runs after it).
const SNAP = `(() => {
  if (window.top !== window) return;
  const snap = () => {
    const M = window.__M ? window.__M() : document.body;
    const rows = M.querySelectorAll("tbody tr");
    return {
      t: Math.round(performance.now()),
      rows: rows.length,
      row1: rows[0] ? rows[0].innerText.replace(/\\s+/g, " ").slice(0, 160) : null,
      text: (M.innerText || "").replace(/\\s+/g, " ").slice(0, 400),
      imgs: M.querySelectorAll("img").length,
    };
  };
  window.__snap = snap;
  const o = new MutationObserver(() => {
    if (window.__perf && window.__perf.cdDom !== null && !window.__atCd) window.__atCd = snap();
  });
  document.addEventListener("DOMContentLoaded", () => o.observe(document, { subtree: true, childList: true, characterData: true }));
  o.observe(document, { subtree: true, childList: true, characterData: true });
})();`;

function pick(which) {
  if (which === "all") return SCENARIOS;
  if (which === "focus") return SCENARIOS.filter((s) => s.focus);
  if (which === "rest") return SCENARIOS.filter((s) => !s.focus);
  return SCENARIOS.filter((s) => which.split(",").includes(s.id));
}

(async () => {
  const [which, mode] = process.argv.slice(2);
  const browser = await chromium.launch({ executablePath: EXE, headless: true });
  for (const sc of pick(which || "focus")) {
    const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 } });
    await ctx.addInitScript({ content: INIT.split("__PERF_SPEC__").join(JSON.stringify(sc.pred)) });
    await ctx.addInitScript({ content: SNAP });
    const page = await ctx.newPage();
    if (mode === "repeat") {
      await page.goto(SITE + sc.path, { waitUntil: "load" });
      await page.waitForTimeout(3000);
      await page.goto("about:blank");
    }
    await page.goto(SITE + sc.path, { waitUntil: "commit" });
    await page.waitForTimeout(5000);
    const r = await page.evaluate(() => ({ cd: window.__perf.cd && Math.round(window.__perf.cd), at: window.__atCd || null, later: window.__snap() }));
    console.log(`== ${sc.id} cd ${r.cd}`);
    console.log(`   at cd   : rows ${r.at && r.at.rows} imgs ${r.at && r.at.imgs} row1 ${r.at && r.at.row1}`);
    console.log(`             ${r.at && r.at.text}`);
    console.log(`   +5 s    : rows ${r.later.rows} imgs ${r.later.imgs} row1 ${r.later.row1}`);
    console.log(`             ${r.later.text}`);
    await ctx.close();
  }
  await browser.close();
})();
