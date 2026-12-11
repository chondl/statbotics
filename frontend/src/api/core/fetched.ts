// The result of reading one prepared file. Import-free, erasable TypeScript.
//   ok         the file was read
//   missing    the file could not be read (absent, unresolvable, network failure)
//   not_found  the file was read and the thing asked for is not in it
export type Fetched<T> =
  | { status: "ok"; data: T }
  | { status: "missing"; path: string }
  | { status: "not_found" };

export const MISSING_DATA_TEXT = "Could not load this page's data";
