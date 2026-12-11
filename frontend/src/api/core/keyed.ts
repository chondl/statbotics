// A page's read result, kept with the key it was read for. Import-free, erasable
// TypeScript.

export type Keyed<R> = { key: string; fetched: R };

// The result for the key the page shows now, or null while there is none: before
// the router has a query (as when the static export prerenders the page), before
// the first read returns, and while a read for a new key is under way.
export function resultFor<R>(state: Keyed<R> | null, key: string | string[] | undefined): R | null {
  if (state === null || typeof key !== "string") return null;
  return state.key === key ? state.fetched : null;
}
