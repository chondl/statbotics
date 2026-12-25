// The sources the failure check judges: sources.json and the contract's two new sources agree
// where both hold one, and every source of every group has its rules.
import { describe, expect, it } from "vitest";
import table from "../../../backend/src/failures/sources.json";
import { GROUPS, groupSources, NEW_SOURCES } from "../../src/failure_check/sources";

describe("the judged sources", () => {
  it("are the contract's new sources as sources.json holds them, where it does", () => {
    for (const [name, s] of NEW_SOURCES) {
      const row = (table.sources as { name: string; late: unknown; visible: unknown }[]).find((r) => r.name === name);
      if (row !== undefined) expect({ late: row.late, visible: row.visible }).toEqual({ late: s.late, visible: s.visible });
    }
    expect([...NEW_SOURCES.keys()].sort()).toEqual(["past-season-run", "writer-switch"]);
  });

  it("each have their rules, in every group", () => {
    for (const group of Object.keys(GROUPS)) expect(groupSources(group).map((s) => s.name)).toEqual(GROUPS[group]);
    expect(() => groupSources("google")).toThrow("no group google");
  });
});
