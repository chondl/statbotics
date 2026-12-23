// The test runtime's `env` (from "cloudflare:test") carries the starter's bindings.
import type { Env as StarterEnv } from "../src/settings";

declare global {
  namespace Cloudflare {
    interface Env extends StarterEnv {}
  }
}
