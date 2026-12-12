// One Chromium per run (plan D23): Playwright from frontend/node_modules if present,
// else from the playwright-cli install; nothing is installed.
import { existsSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { homedir } from "node:os";
import { join } from "node:path";

const require = createRequire(import.meta.url);
const CLI_PLAYWRIGHT = "/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core";

function loadPlaywright() {
  for (const name of ["playwright", "playwright-core", "@playwright/test"]) {
    try {
      return require(name);
    } catch (e) {
      // not in frontend/node_modules
    }
  }
  if (existsSync(CLI_PLAYWRIGHT)) return require(CLI_PLAYWRIGHT);
  throw new Error(`Playwright not found in frontend/node_modules nor at ${CLI_PLAYWRIGHT}`);
}

// The newest installed Chromium, when the library's own revision is not installed.
function chromiumPath() {
  const roots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    join(homedir(), ".cache/ms-playwright"),
    "/opt/ms-playwright",
  ];
  const found = [];
  for (const root of roots) {
    if (!root || !existsSync(root)) continue;
    for (const dir of readdirSync(root)) {
      const m = /^chromium-(\d+)$/.exec(dir);
      if (!m) continue;
      for (const sub of ["chrome-linux-arm64", "chrome-linux64", "chrome-linux"]) {
        const exe = join(root, dir, sub, "chrome");
        if (existsSync(exe)) found.push({ rev: Number(m[1]), exe });
      }
    }
  }
  found.sort((a, b) => b.rev - a.rev);
  return found[0]?.exe;
}

// No host name resolves except 127.0.0.1, so no request leaves the container whatever a
// page asks for; the test records such requests from the page's request events.
const OPTIONS = {
  headless: true,
  args: ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
};

export async function launchBrowser() {
  const { chromium } = loadPlaywright();
  try {
    return await chromium.launch(OPTIONS);
  } catch (e) {
    const exe = chromiumPath();
    if (!exe) throw e;
    return chromium.launch({ ...OPTIONS, executablePath: exe });
  }
}
