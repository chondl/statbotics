// The starter's suite runs inside workerd, locally, through Cloudflare's Vitest integration,
// with the packages the API Worker installs (make test-watcher-starter links them). It
// reaches nothing outside the machine: TBA and Cloudflare's purge interface are answered by
// the suite's fakes (test/fakes.ts), the containers by a fake machine, and any other
// outbound fetch is refused. The settings are given here, never as defaults in
// wrangler.toml; the intervals are the design's, since time is a clock the suite moves.
import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

// No fetch of Cloudflare's request metadata when the local runtime starts (as in the API
// Worker's configuration).
process.env.CLOUDFLARE_CF_FETCH_ENABLED = "false";

export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.toml" },
      miniflare: {
        bindings: {
          RELEASE_COMMIT: "a".repeat(40),
          CURRENT_SEASON: "2026",
          TBA_URL: "https://tba.test/api/v3/",
          TBA_AUTH_KEY: "tba-key-for-tests",
          DATA_ADDRESS: "data-matchday-statbotics.popcornpenguins.com",
          ZONE_ID: "zone-for-tests",
          PURGE_TOKEN: "purge-token-for-tests",
          WATCHER_CYCLE_S: "30",
          WATCHER_NEAR_DAYS: "7",
          WATCHER_MID_DAYS: "60",
          WATCHER_MID_S: "300",
          WATCHER_FAR_S: "1800",
          WATCHER_ENDED_S: "300",
          WATCHER_LEASE_S: "30",
          WATCHER_INSTANCE_TYPE: '{"vcpu": 1, "memoryMib": 2048, "diskMb": 8192}',
          NIGHTLY_INSTANCE_TYPE: '{"vcpu": 1, "memoryMib": 4096, "diskMb": 8192}',
          WATCHER_SETTING_NAMES: "CURRENT_SEASON,TBA_URL,TBA_AUTH_KEY",
          // The suite's starter is a rehearsal's (its TBA address is not TBA's own), so it
          // holds the rehearsal's two settings.
          WITHOUT_PLAY: "[]",
          STARTER_REHEARSAL_TOKEN: "rehearsal-token-for-tests",
        },
        outboundService: () => {
          throw new Error("outbound fetch refused in the starter's tests");
        },
      },
    }),
  ],
  test: {
    reporters: ["dot"],
    // A passing test prints nothing: the starter's lines are shown only for a failure.
    silent: "passed-only",
    // One runtime for every file (each test starts from empty storage and installs its own
    // fakes, test/fakes.ts `fresh`), saving a runtime's start per file.
    isolate: false,
    // The bound only ends a test that hangs; no test passes or fails by its time.
    testTimeout: 120_000,
    maxWorkers: 1,
  },
});
