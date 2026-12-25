// The sources the failure check judges and their rules: the server's table
// (backend/src/failures/sources.json) and the groups the switch record names
// (backend/tests/data/writer_state_contract.json, `judged`; the watcher-in-production plan,
// interface 3). Both files are bundled, so the rules have one home each.
//
// The contract's `new_sources` are the two sources interface 3 adds, `writer-switch` and
// `past-season-run`, in the form sources.json takes them; where sources.json holds one too,
// the two must agree (test/failure_check/sources.test.ts).
import contract from "../../../backend/tests/data/writer_state_contract.json";
import table from "../../../backend/src/failures/sources.json";

export type Late = { rule: string; minutes?: number; seconds?: number };
export type Visible = { minutes?: number; until?: string; counted?: boolean };
export type Source = { name: string; late: Late; visible: Visible };

export type Writer = "tick" | "switching" | "watcher" | "returning";
export const WRITERS: readonly Writer[] = ["tick", "switching", "watcher", "returning"];

function source(s: { name: string; late: Late; visible: Visible }): Source {
  return { name: s.name, late: s.late, visible: s.visible };
}

const fromTable = new Map<string, Source>((table.sources as unknown as Source[]).map((s) => [s.name, source(s)]));

export const NEW_SOURCES: ReadonlyMap<string, Source> = new Map(
  Object.values(contract.judged.new_sources as unknown as Record<string, Source>).map((s) => [s.name, source(s)]),
);

export const SOURCES: ReadonlyMap<string, Source> = new Map([
  ...[...NEW_SOURCES].filter(([name]) => !fromTable.has(name)),
  ...fromTable,
]);

export const BY_WRITER = contract.judged.by_writer as Record<Writer, string>;
export const GROUPS = contract.judged.groups as Record<string, readonly string[]>;

/** The sources of a group, each with its rules; a name with none is an error in the files. */
export function groupSources(group: string): Source[] {
  const names = GROUPS[group];
  if (names === undefined) throw new Error(`no group ${group} in writer_state_contract.json`);
  return names.map((name) => {
    const s = SOURCES.get(name);
    if (s === undefined) throw new Error(`the source ${name} of the group ${group} is in neither sources.json nor the contract`);
    return s;
  });
}
