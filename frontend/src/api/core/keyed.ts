// A page's read result, kept with the key it was read for. Import-free, erasable
// TypeScript.

export type Keyed<R> = { key: string; fetched: R };

// The result for the key the page shows now, or null while there is none: before
// the router has a query (as when the static export prerenders the page), before
// the first read returns, and while a read for a new key is under way.
// Results by the key each was read for (a season, a filter set), for pages that keep
// earlier keys' results while the visitor moves between them. A result is recorded under
// the key its read was started for, so a read that answers after the page has moved on
// never shows under the new key, and a failed key never blocks reading another.
export type ByKey<R> = { [key: string]: R };

export function withResult<R>(map: ByKey<R>, key: string, fetched: R): ByKey<R> {
  return { ...map, [key]: fetched };
}

export function resultAt<R>(map: ByKey<R>, key: string | string[] | undefined): R | null {
  if (typeof key !== "string") return null;
  return Object.prototype.hasOwnProperty.call(map, key) ? map[key] : null;
}

export function resultFor<R>(state: Keyed<R> | null, key: string | string[] | undefined): R | null {
  if (state === null || typeof key !== "string") return null;
  return state.key === key ? state.fetched : null;
}
