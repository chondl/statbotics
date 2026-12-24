// `yarn test:pages`: builds a test export whose data address is the fake one, then runs the
// page suite in one process (the fakes and Chromium are started once for every file).
// PAGES_SKIP_EXPORT=1 reuses frontend/out when it is already such an export. Files named as
// arguments (paths from frontend/) run alone, in place of every file of the suite.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { DATA_ORIGIN } from "./fakeData.mjs";
import { SENTRY_DSN } from "./fakeSentry.mjs";
import { SITE_RELEASE } from "./fakeSite.mjs";

// The export's six settings (next.config.js refuses without them): the data address and the
// address for error reports are the fakes'; the server address resolves nowhere (no page
// test opens a filtered tab); every browser reports.
const SETTINGS = {
  PROD: "False",
  BACKEND_URL: "http://127.0.0.1:9/v3/site",
  BUCKET_URL: DATA_ORIGIN,
  RELEASE_COMMIT: SITE_RELEASE,
  SENTRY_DSN,
  SENTRY_REPORT_SHARE: "1",
};

const FRONTEND = fileURLToPath(new URL("../..", import.meta.url));
const started = Date.now();

if (!process.env.PAGES_SKIP_EXPORT) {
  const t = Date.now();
  const exp = spawnSync("yarn", ["export"], {
    cwd: FRONTEND,
    env: { ...process.env, ...SETTINGS },
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  });
  if (exp.status !== 0) {
    process.stdout.write(exp.stdout + exp.stderr);
    console.log(`export failed (exit ${exp.status})`);
    process.exit(1);
  }
  console.log(`export for ${DATA_ORIGIN}: ${((Date.now() - t) / 1000).toFixed(1)} s`);
}

const run = spawnSync(
  process.execPath,
  [
    "--test",
    "--test-isolation=none",
    "--test-concurrency=1",
    "--test-reporter=./tests/pages/reporter.mjs",
    ...(process.argv.length > 2 ? process.argv.slice(2) : ["tests/pages/*.test.mjs"]),
  ],
  { cwd: FRONTEND, stdio: "inherit" }
);
console.log(`test:pages total: ${((Date.now() - started) / 1000).toFixed(1)} s`);
process.exit(run.status ?? 1);
