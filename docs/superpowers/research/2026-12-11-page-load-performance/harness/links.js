// Exploration helper: print the links (and inputs) in the main column of each address.
const { chromium } = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
const EXE = process.env.HOME + "/.cache/ms-playwright/chromium-1255/chrome-linux-arm64/chrome";
(async () => {
  const b = await chromium.launch({ executablePath: EXE });
  const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
  for (const path of process.argv.slice(2)) {
    try {
      await p.goto("https://statbotics.popcornpenguins.com" + path);
      await p.waitForTimeout(3000);
      const out = await p.evaluate(() => {
        const m = document.querySelector("#__next .min-h-screen > :nth-child(2)") || document.body;
        const links = [...m.querySelectorAll("a")].map((a) => a.getAttribute("href")).slice(0, 25).join(" ");
        const inputs = [...m.querySelectorAll("input")].map((i) => i.id).join(" ");
        return "links: " + links + "\ninputs: " + inputs;
      });
      console.log("==", path, "\n" + out);
    } catch (e) {
      console.log("==", path, "ERROR", e.message);
    }
  }
  await b.close();
})();
