// The test runtime's `env` (from "cloudflare:test") carries the Worker's bindings.
import type { Env as WorkerEnv } from "../src/types";

declare global {
  namespace Cloudflare {
    interface Env extends WorkerEnv {}
  }
}
