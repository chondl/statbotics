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
        },
        outboundService: () => {
          throw new Error("outbound fetch refused in the API Worker's tests");
        },
      },
    }),
  ],
  test: {
    reporters: ["dot"],
  },
});
