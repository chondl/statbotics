// The API Worker's suite runs inside workerd, locally, through Cloudflare's Vitest
// integration. It reaches nothing outside the machine: every outbound fetch is refused
// (test/step0/outbound.test.ts shows it). The Worker's settings are given here, never
// as defaults in wrangler.toml, so a deploy has only what `make ship` passes.
import { cloudflareTest } from "@cloudflare/vitest-plugin";
import { defineConfig } from "vitest/config";

export const TEST_TOKEN = "contract-token";

export default defineConfig({
  plugins: [
    cloudflareTest({
      wrangler: { configPath: "./wrangler.toml" },
      miniflare: {
        bindings: {
          RELEASE_COMMIT: "0".repeat(40),
          SENTRY_DSN: "",
          PUBLISH_PROBE: "0",
          IDLE_PROBE: "0",
          ROW_STORE_TOKEN: TEST_TOKEN,
          LIMITS_ACT: "0",
          SERVER_ORIGIN: "https://server.statbotics.invalid",
          COPY_TOKEN: "copy-token-for-tests",
        },
        outboundService: () => {
          throw new Error("outbound fetch refused in the API Worker's tests");
        },
      },
    }),
  ],
  test: {
    reporters: ["dot"],
    // A test never passes or fails by how long it took: on a loaded machine the local
    // runtime's first request in a file can take seconds. The bound only ends a test that
    // hangs.
    testTimeout: 120_000,
  },
});
