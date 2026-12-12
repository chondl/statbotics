// `yarn test:pages`: builds a test export whose data address is the fake one, then runs the
// page suite in one process (the fakes and Chromium are started once for every file).
// PAGES_SKIP_EXPORT=1 reuses frontend/out when it is already such an export.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { DATA_ORIGIN } from "./fakeData.mjs";

const FRONTEND = fileURLToPath(new URL("../..", import.meta.url));
const started = Date.now();

if (!process.env.PAGES_SKIP_EXPORT) {
  const t = Date.now();
  const exp = spawnSync("yarn", ["export"], {
    cwd: FRONTEND,
    env: { ...process.env, BUCKET_URL: DATA_ORIGIN },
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
    "tests/pages/*.test.mjs",
  ],
  { cwd: FRONTEND, stdio: "inherit" }
);
console.log(`test:pages total: ${((Date.now() - started) / 1000).toFixed(1)} s`);
process.exit(run.status ?? 1);
