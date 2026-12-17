// The filtered match boards of the Records page, answered from the row store
// (interfaces, section 7.5): the server's answer, byte for byte.
import { describe, expect, it } from "vitest";
import { answerNoteworthy, type NoteworthyParams } from "../../src/site";
import { byteLength, sha256, VECTORS, withVectors } from "./vectors";

const PART_BOARDS = ["high_auto_score", "high_teleop_score", "high_endgame_score"];

function listedKeys(body: string): unknown {
  const answer = JSON.parse(body) as Record<string, unknown>;
  return Object.fromEntries(
    Object.entries(answer).map(([board, rows]) =>
      board === "records"
        ? [board, Object.fromEntries(Object.entries(rows as Record<string, { key: string }[]>).map(([b, rs]) => [b, rs.map((r) => r.key)]))]
        : [board, (rows as { key: string }[]).map((r) => r.key)],
    ),
  );
}

describe("the filtered match boards", () => {
  it("each vector's answer is the server's, byte for byte", async () => {
    expect(VECTORS.noteworthy.length).toBeGreaterThan(10);
    for (const v of VECTORS.noteworthy) {
      const got = await withVectors((sql) => answerNoteworthy(sql, v.year, v.params as NoteworthyParams, VECTORS.meta));
      expect(got.status, v.request).toBe(v.status);
      expect(listedKeys(got.body), v.request).toEqual(v.keys);
      expect(byteLength(got.body), v.request).toBe(v.length);
      expect(await sha256(got.body), v.request).toBe(v.sha256);
    }
  });

  it("noteworthy's part boards are in records only for meta.breakdown_seasons", async () => {
    const year = VECTORS.year;
    const meta = { ...VECTORS.meta, breakdown_seasons: (VECTORS.meta.breakdown_seasons ?? []).filter((y) => y !== year) };
    const got = await withVectors((sql) => answerNoteworthy(sql, year, {}, meta));
    const answer = JSON.parse(got.body) as Record<string, unknown> & { records: Record<string, unknown[]> };
    for (const board of PART_BOARDS) {
      expect(answer[board]).toHaveLength(30);
      expect(answer.records).not.toHaveProperty(board);
    }
    expect(Object.keys(answer.records)).toEqual([
      "high_score", "combined_score", "losing_score", "upsets", "blowouts", "closest_playoff",
    ]);
  });

  it("a season the row store holds no match of has every board empty", async () => {
    const got = await withVectors((sql) => answerNoteworthy(sql, 2015, {}, VECTORS.meta));
    expect(got).toEqual({
      status: 200,
      body:
        '{"high_score":[],"combined_score":[],"losing_score":[],"upsets":[],"blowouts":[],' +
        '"closest_playoff":[],"records":{"high_score":[],"combined_score":[],"losing_score":[],' +
        '"upsets":[],"blowouts":[],"closest_playoff":[]}}',
    });
  });
});
