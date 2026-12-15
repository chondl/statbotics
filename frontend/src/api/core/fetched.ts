// The result of reading one prepared file. Import-free, erasable TypeScript.
//   ok         the file was read
//   missing    the file could not be read (absent, unresolvable, network failure)
//   not_found  the file was read and the thing asked for is not in it
// storedAt: set when a stored copy is served after a failed read (its fetch time, ms).
// httpStatus: the answer's status when one arrived, null on a network failure.
export type Fetched<T> =
  | { status: "ok"; data: T; storedAt?: number }
  | { status: "missing"; path: string; httpStatus?: number | null }
  | { status: "not_found" };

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
