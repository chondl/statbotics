// The row store's holder check (docs/superpowers/specs/2026-12-23-match-day-watcher-design-details.md,
// "The write right" and "Interfaces between the units").
//
// The watcher opens each publish with the holder number of the write right it holds, and the
// row store refuses a publish from an older holder: one whose number is below the highest it
// has seen, kept in the row store's meta (`holder`). The setting ROW_STORE_HOLDER says whether
// the row store takes the field: `required` (a watcher's row store) or `none` (the tick's,
// production's until the cutover), with no default.
import { Refused } from "../row_store";
import type { Env } from "../types";

export type HolderMode = "required" | "none";

// The code of the older holder's refusal, which the watcher reads as its write right lost.
export const HOLDER_OLDER = "holder-older";

// The setting's value; any other is a fault of the deploy, named.
export function holderMode(env: Env): HolderMode {
  const value = env.ROW_STORE_HOLDER;
  if (value === "required" || value === "none") return value;
  throw new Error("the setting ROW_STORE_HOLDER is neither required nor none");
}

// The highest holder seen once the publish opening `body` is taken, or the refusal:
// with `none`, a body carrying `holder`; with `required`, a body without a whole positive
// `holder`, and one below `highest` (409, naming both).
export function checkHolder(mode: HolderMode, body: Record<string, unknown>, highest: number | null): number | null {
  if (mode === "none") {
    if ("holder" in body) throw new Refused(400, "bad field: holder (this row store takes no holder)");
    return highest;
  }
  const holder = body.holder;
  if (typeof holder !== "number" || !Number.isInteger(holder) || holder < 1) throw new Refused(400, "bad field: holder");
  if (highest !== null && holder < highest) throw new Refused(409, `holder ${holder} is older than ${highest}`, HOLDER_OLDER);
  return highest === null ? holder : Math.max(highest, holder);
}
