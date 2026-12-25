// The result of reading one prepared file. Import-free, erasable TypeScript.
//   ok         the file was read
//   missing    the file could not be read (absent, unresolvable, network failure)
//   not_found  the file was read and the thing asked for is not in it
// storedAt: set when a stored copy is served after a failed read (its fetch time, ms).
// digest: an event file's, the first 12 hex digits of the SHA-256 of its bytes, which the
// reader takes and the store keeps with the copy (the season-file design's Choice 3).
// httpStatus: the answer's status when one arrived, null on a network failure.
// read: what the reader asked for, which its status line's report carries (ReadNote).
export type Fetched<T> =
  | { status: "ok"; data: T; storedAt?: number; digest?: string }
  | { status: "missing"; path: string; httpStatus?: number | null; read?: ReadNote }
  | { status: "not_found" };

// How the reader came by the index a read resolved through: `network`, asked with cache
// "no-cache" (a client that ignores "no-cache" may still answer it from its own old copy:
// the index's cycle then shows its age); `fresh-address`, asked again at an address no
// cache can hold, after a file the index named answered 404; `browser-copy`, the
// browser's own copy (a past season's prefetch).
export type IndexFrom = "network" | "fresh-address" | "browser-copy";

// The index a read resolved through: its `cycle` (when it was written, ISO time; null
// when the index names none) and how the reader came by it.
export type IndexNote = { cycle: string | null; from: IndexFrom };

// What a failed read asked for. `address`: the key at the data address of the file that
// failed (`v2/event/2026laman.c8367b82fdd3.bin`, a team part file, a live copy), without
// the host (the reader reads only the data address); null when the index named none.
// `index`: the index it resolved through, null for a live copy or a fixed address.
// `retried`: the read asked for the index again at a fresh address after a 404.
export type ReadNote = { address: string | null; index: IndexNote | null; retried: boolean };

// A read that worked only through the index read again at a fresh address: the index first
// used (`stale`) named `staleAddress`, which answered 404 (the file, or its team part file);
// the fresh index (`fresh`) named `address`, which was read. Keys without the host. The
// page shows its data; the collector reports it (reportRecoveredRead), so an index older
// than the files it names is heard though no visitor sees it.
export type RecoveredRead = {
  path: string;
  stale: IndexNote;
  staleAddress: string | null;
  fresh: IndexNote;
  address: string;
};

// A URL at the data address without its origin: the key the reader asked for.
export function addressKey(url: string): string {
  return url.replace(/^[a-z][a-z0-9+.-]*:\/\/[^/]+\//i, "");
}

export const MISSING_DATA_TEXT = "Could not load this page's data";

// The line where the status line would be when a stored copy is drawn because the read
// failed (F10.1): "Could not update this page's data. Showing a copy from Fri, Dec 11,
// 7:41 PM." The date and time are in the browser's own language and time zone.
export function notUpdatedText(storedAt: number): string {
  const when = new Date(storedAt).toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  return `Could not update this page's data. Showing a copy from ${when}.`;
}
