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
