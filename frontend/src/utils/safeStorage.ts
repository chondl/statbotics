// Guarded JSON reads and writes on a Storage (localStorage or sessionStorage).
// Import-free, erasable TypeScript. Callers pass the page's storage, or null where it
// cannot be used.

type StorageHost = { readonly localStorage: Storage; readonly sessionStorage: Storage };
type StorageKind = "localStorage" | "sessionStorage";

const pageHost = (): StorageHost | null => (typeof window === "undefined" ? null : window);

// The page's storage of one kind, or null where there is none (the export's build) or the
// browser refuses even its access (site data blocked by the visitor).
function storageOrNull(kind: StorageKind, host: Pick<StorageHost, StorageKind> | null): Storage | null {
  try {
    return host === null ? null : host[kind];
  } catch (e) {
    return null;
  }
}

// localStorage: when blocked, hints are neither read nor written, so pages are drawn
// later with nothing missing.
export function localStorageOrNull(
  host: { readonly localStorage: Storage } | null = pageHost()
): Storage | null {
  return storageOrNull("localStorage", host as Pick<StorageHost, StorageKind> | null);
}

// sessionStorage (the reader's place kept for the visit): when blocked, the place is
// looked up again on each page that needs it.
export function sessionStorageOrNull(
  host: { readonly sessionStorage: Storage } | null = pageHost()
): Storage | null {
  return storageOrNull("sessionStorage", host as Pick<StorageHost, StorageKind> | null);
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
