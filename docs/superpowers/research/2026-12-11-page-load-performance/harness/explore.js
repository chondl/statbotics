// Exploration helper (not part of the measurement): load addresses, print the requests
// that leave the site's own static chunks, and a short picture of the main column.
// Usage: node explore.js <path> [<path> ...]   (a path may end in "@Tab Title" to click a tab)
const { chromium } = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
const SITE = "https://statbotics.popcornpenguins.com";
const EXE = process.env.HOME + "/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome";

(async () => {
  const browser = await chromium.launch({ executablePath: EXE, headless: true });
  for (const arg of process.argv.slice(2)) {
    const [path, tab] = arg.split("@");
    const page = await browser.newPage({ viewport: { width: 1366, height: 900 } });
    let t0 = Date.now();
    page.on("requestfinished", async (r) => {
      const u = r.url();
      if (u.includes("/_next/") || u.startsWith("data:")) return;
      const resp = await r.response();
      const s = await r.sizes().catch(() => ({}));
      console.log("  REQ", Date.now() - t0, r.method(), resp && resp.status(), s.responseBodySize, u.slice(0, 120));
    });
    page.on("requestfailed", (r) => console.log("  FAIL", r.url(), r.failure()?.errorText));
    page.on("console", (m) => { if (m.type() === "error") console.log("  CONSOLE", m.text().slice(0, 200)); });
    console.log("==", arg);
    await page.goto(SITE + path, { waitUntil: "load" });
    await page.waitForTimeout(3500);
    if (tab) {
      t0 = Date.now();
      console.log("  -- click tab", tab);
      await page.getByText(tab, { exact: true }).first().click();
      await page.waitForTimeout(3500);
    }
    const info = await page.evaluate(() => {
      const main = document.querySelector(".max-w-\\[1280px\\]") || document.body;
      const text = (main.innerText || "").replace(/\s+/g, " ").slice(0, 500);
      return `  url=${location.pathname}${location.search}${location.hash} tr=${main.querySelectorAll("tbody tr").length} svg=${main.querySelectorAll("svg").length} canvas=${main.querySelectorAll("canvas").length} hc=${main.querySelectorAll(".highcharts-container").length}\n  TEXT ${text}`;
    });
    console.log(info);
    await page.close();
  }
  await browser.close();
})();
