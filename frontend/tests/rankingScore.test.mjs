import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { dqCount, rankingScore } from "../src/pagesContent/event/[event_id]/rankingScore.ts";

const match = (red, blue, extra = {}) => ({
  elim: false,
  status: "Completed",
  result: { winner: "red" },
  alliances: {
    red: { team_keys: red, surrogate_team_keys: [], dq_team_keys: [], ...(extra.red ?? {}) },
    blue: { team_keys: blue, surrogate_team_keys: [], dq_team_keys: [], ...(extra.blue ?? {}) },
  },
  ...(extra.match ?? {}),
});

test("a disqualified match counts as played with no RPs: 1323 at 2026cancmp ranks on 4.33", () => {
  // 52 RPs in 11 counted matches, and qm61 where 1323 was disqualified.
  const matches = [
    match([1323, 254, 6238], [1678, 971, 649], { red: { dq_team_keys: [1323] } }),
    match([1323, 4, 5], [6, 7, 8]),
  ];
  assert.equal(dqCount(1323, matches), 1);
  assert.equal(rankingScore(1323, { rps: 52, count: 11 }, matches).toFixed(2), "4.33");
  // Partners keep their own figure.
  assert.equal(rankingScore(254, { rps: 30, count: 10 }, matches), 3);
});

test("on the recorded 2026cancmp event file, 1323 shows the official 4.33", () => {
  const event = JSON.parse(
    readFileSync(new URL("./fixtures/event-2026cancmp.json", import.meta.url), "utf8")
  );
  const te = event.team_events.find((t) => t.team === 1323);
  assert.equal(te.record.qual.rps_per_match.toFixed(2), "4.73");
  assert.equal(rankingScore(1323, te.record.qual, event.matches).toFixed(2), "4.33");
  // Every team never disqualified keeps the stored figure.
  for (const t of event.team_events.filter((t) => t.team !== 1323)) {
    assert.equal(
      rankingScore(t.team, t.record.qual, event.matches).toFixed(4),
      t.record.qual.rps_per_match.toFixed(4)
    );
  }
});

test("surrogate, playoff, unplayed and unscored matches are not counted", () => {
  const matches = [
    match([1, 2, 3], [4, 5, 6], { red: { dq_team_keys: [1], surrogate_team_keys: [1] } }),
    match([1, 2, 3], [4, 5, 6], { red: { dq_team_keys: [1] }, match: { elim: true } }),
    match([1, 2, 3], [4, 5, 6], { red: { dq_team_keys: [1] }, match: { status: "Upcoming" } }),
    match([1, 2, 3], [4, 5, 6], {
      red: { dq_team_keys: [1] },
      match: { result: { winner: null } },
    }),
  ];
  assert.equal(dqCount(1, matches), 0);
  assert.equal(rankingScore(1, { rps: 10, count: 5 }, matches), 2);
});

test("no matches yet gives 0, not a division by zero", () => {
  assert.equal(rankingScore(1, { rps: 0, count: 0 }, []), 0);
  assert.equal(rankingScore(1, undefined, []), 0);
});
