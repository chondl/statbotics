// A row store binding that records the calls the Worker makes of each row store, and can
// make reads of a kind fail.
import { env } from "cloudflare:test";
import type { Env, ReadRequest } from "../../src/types";

export type Recorded = { store: string; method: string; req?: ReadRequest };

export function recording(failReads: (req: ReadRequest) => boolean = () => false): { binding: Env["ROW_STORE"]; calls: Recorded[] } {
  const calls: Recorded[] = [];
  const real = env.ROW_STORE;
  const names = new Map<string, string>();
  const binding = {
    idFromName: (name: string) => {
      const id = real.idFromName(name);
      names.set(id.toString(), name);
      return id;
    },
    get: (id: DurableObjectId, options?: DurableObjectNamespaceGetDurableObjectOptions) => {
      const stub = real.get(id, options);
      const store = names.get(id.toString()) as string;
      return new Proxy(stub, {
        get(target, method) {
          const value = Reflect.get(target, method);
          if (typeof method !== "string" || typeof value !== "function") return value;
          return (...args: unknown[]) => {
            const req = method === "read" ? (args[0] as ReadRequest) : undefined;
            calls.push({ store, method, req });
            if (req !== undefined && failReads(req)) return Promise.reject(new Error("the probe read failed"));
            // A stub's method is itself an RPC stub: it is called, never `apply`'d.
            return (target as unknown as Record<string, (...a: unknown[]) => unknown>)[method](...args);
          };
        },
      });
    },
  } as unknown as Env["ROW_STORE"];
  return { binding, calls };
}
