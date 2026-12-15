// Guarded JSON reads and writes on a Storage (localStorage). Import-free, erasable
// TypeScript. Callers pass the page's localStorage, or null where it cannot be used.

// The page's localStorage, or null where there is none (the export's build) or the
// browser refuses even its access (site data blocked by the visitor): hints are then
// neither read nor written, so pages are drawn later with nothing missing.
export function localStorageOrNull(
  host: { readonly localStorage: Storage } | null = typeof window === "undefined" ? null : window
): Storage | null {
  try {
    return host === null ? null : host.localStorage;
  } catch (e) {
    return null;
  }
}

export function readJson<T>(storage: Storage | null, key: string, fallback: T): T {
  if (!storage) return fallback;
  try {
    const raw = storage.getItem(key);
    if (raw === null) return fallback;
    return JSON.parse(raw) as T;
  } catch (e) {
    return fallback;
  }
}

export function writeJson(storage: Storage | null, key: string, value: unknown): boolean {
  if (!storage) return false;
  try {
    storage.setItem(key, JSON.stringify(value));
    return true;
  } catch (e) {
    return false;
  }
}
