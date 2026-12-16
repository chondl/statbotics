// An element's class list from its parts. A part may be a condition (`open && "hidden"`):
// a false, null, undefined or empty part adds nothing, so no class list carries the word
// "false". Import-free, erasable TypeScript, tested by tests/classnames.test.mjs.
export function classnames(...parts: (string | false | null | undefined)[]): string {
  return parts.filter((p): p is string => typeof p === "string" && p !== "").join(" ");
}
