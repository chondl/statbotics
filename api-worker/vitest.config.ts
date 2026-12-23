// The API Worker's suite runs inside workerd, locally, through Cloudflare's Vitest
// integration. It reaches nothing outside the machine: every outbound fetch is refused
// (test/step0/outbound.test.ts shows it). The Worker's settings are given here, never
// as defaults in wrangler.toml, so a deploy has only what `make ship` passes.
import { availableParallelism } from "node:os";
import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export const TEST_TOKEN = "contract-token";

// No fetch of Cloudflare's request metadata (cf.json) when the local runtime starts:
// Miniflare fetches it unless NODE_ENV is "test", and an agent container sets
// NODE_ENV=development; the plugin's runtimes do not take Miniflare's `cf` option, so
// Miniflare's own switch is set for this process. `request.cf` is the runtime's fixed
// stand-in.
process.env.CLOUDFLARE_CF_FETCH_ENABLED = "false";

export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.toml" },
      miniflare: {
        bindings: {
          RELEASE_COMMIT: "0".repeat(40),
          SENTRY_DSN: "",
          TEST_ADDRESS: "api-test-statbotics.popcornpenguins.com",
          WORKER_NAME: "statbotics-api-worker",
          ROW_STORE_TOKEN: TEST_TOKEN,
          // Production acts (1); the suite's default stays 0 because several suites send
          // bursts from one client, which acting would queue on the real clock. The acting
          // path is tested at the entry with a stand-in queue (join/observers.test.ts, "the
          // limits, acting") and in the queue itself (q3/client_queue.test.ts).
          LIMITS_ACT: "0",
          SERVER_ORIGIN: "https://server.statbotics.invalid",
          COPY_TOKEN: "copy-token-for-tests",
          // Production's value until the watcher's cutover; test/row_store/holder.test.ts
          // calls the Worker with "required" too.
          ROW_STORE_HOLDER: "none",
        },
        outboundService: () => {
          throw new Error("outbound fetch refused in the API Worker's tests");
        },
      },
    }),
  ],
  test: {
    reporters: ["dot"],
    // test-http/ runs under Node's own runner, with Miniflare over HTTP (make test-api-worker).
    exclude: ["**/node_modules/**", "test-http/**"],
    // A test never passes or fails by how long it took: on a loaded machine the local
    // runtime's first request in a file can take seconds. The bound only ends a test that
    // hangs.
    testTimeout: 120_000,
    // Each test runner is a local runtime (workerd) that must start within vitest's own
    // bound, a fixed 90 s (WORKER_START_TIMEOUT in vitest 5, no setting changes it). By
    // default vitest starts one runner per CPU less one, all at once, and on a machine
    // busy with other work those starts compete with each other and outlast the bound
    // ("Timeout starting cloudflare-pool runner", seen at the phase 3 units' runs). Half
    // the CPUs keeps the starts few while the suite stays parallel.
    maxWorkers: Math.max(1, Math.floor(availableParallelism() / 2)),
  },
});
