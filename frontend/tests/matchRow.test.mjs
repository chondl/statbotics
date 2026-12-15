import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { dotSlotWidth, hasSeasonRecord, toMatchRowData, winCell } from "../src/components/matchRow.ts";

const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/event-2026cancmp.json", import.meta.url), "utf8")
);
const match = (key) => fixture.matches.find((m) => m.key === `2026cancmp_${key}`);

test("a match becomes the row the tables and the home page share", () => {
  // The recorded file predates display_name; every season's files carry it now (F8.1).
  const row = toMatchRowData({ ...match("sf4m1"), display_name: "Playoff Match 4" });
  assert.deepEqual(row, {
    key: "2026cancmp_sf4m1",
    name: "Playoff Match 4",
    red: [6036, 3501, 5940],
    blue: [8, 841, 5026],
    red_alliance: null,
    blue_alliance: null,
    red_score: 486,
    blue_score: 495,
    winner: "blue",
    pred_winner: "red",
    red_win_prob: 0.5003,
    red_score_pred: 565.61,
    blue_score_pred: 565.52,
    time: 1776027720,
    predicted_time: 1776027793,
    status: "Completed",
  });
  const named = toMatchRowData({
    ...match("sf4m1"),
    display_name: "Playoff Match 4",
    red_alliance: "A3",
    blue_alliance: "A6",
  });
  assert.equal(named.name, "Playoff Match 4");
  assert.equal(named.red_alliance, "A3");
  assert.equal(named.blue_alliance, "A6");
});

test("an unplayed match has no scores and no winner", () => {
  const row = toMatchRowData({ ...match("sf4m1"), status: "Upcoming", result: {} });
  assert.equal(row.winner, null);
  assert.equal(row.red_score, null);
  assert.equal(row.blue_score, null);
});

test("predicted-winner perspective: green when the favorite won, red otherwise, said in words too", () => {
  // Playoff Match 4: red favored at 50%, blue won.
  assert.deepEqual(winCell(toMatchRowData(match("sf4m1")), null), {
    text: "Red 50%",
    color: "red",
    title: "Red 50%: the favorite lost or tied",
  });
  // Finals 2: red (Alliance 1) favored and won.
  const f1 = toMatchRowData(match("f1m2"));
  assert.equal(f1.winner, "red");
  const cell = winCell(f1, null);
  assert.equal(cell.color, "green");
  assert.match(cell.title, /^Red \d+%: the favorite won$/);
  assert.match(cell.text, /^Red \d+%$/);
});

test("team perspective: the team's own chance, green when its alliance won", () => {
  const qm13 = toMatchRowData(match("qm13"));
  const mine = qm13.red.includes(254) ? "red" : "blue";
  const cell = winCell(qm13, 254);
  assert.equal(cell.color, qm13.winner === mine ? "green" : "red");
  assert.ok(
    cell.title.endsWith(
      qm13.winner === mine ? ": the team's alliance won" : ": the team's alliance lost or tied"
    )
  );
  const p = Math.round(qm13.red_win_prob * 100);
  const favP = p > 50 ? p : 100 - p;
  const favored = qm13.pred_winner === mine;
  assert.equal(cell.text, `${favored ? "Win" : "Lose"} ${favored ? favP : 100 - favP}%`);
});

test("before play the cell is white and says only the prediction", () => {
  const row = { ...toMatchRowData(match("sf4m1")), winner: null, red_score: null, blue_score: null };
  assert.deepEqual(winCell(row, null), { text: "Red 50%", color: "white", title: "Red 50%" });
  assert.deepEqual(winCell(row, 8), { text: "Lose 50%", color: "white", title: "Lose 50%" });
});

test("a tie is red under both perspectives", () => {
  const row = { ...toMatchRowData(match("sf4m1")), winner: "tie" };
  assert.equal(winCell(row, null).color, "red");
  assert.equal(winCell(row, 8).color, "red");
  assert.equal(winCell(row, 8).title, "Lose 50%: the team's alliance lost or tied");
});

test("a team not in the match is shown from the predicted winner's side", () => {
  assert.deepEqual(winCell(toMatchRowData(match("sf4m1")), 254), {
    text: "Red 50%",
    color: "red",
    title: "Red 50%: the favorite lost or tied",
  });
});

test("whole percentages as today: 100 - p for the underdog's side", () => {
  const row = { ...toMatchRowData(match("sf4m1")), red_win_prob: 0.83, winner: null };
  assert.equal(winCell(row, null).text, "Red 83%");
  assert.equal(winCell(row, 8).text, "Lose 17%");
  assert.equal(winCell(row, 6036).text, "Win 83%");
  const blueFav = { ...row, red_win_prob: 0.2, pred_winner: "blue" };
  assert.equal(winCell(blueFav, null).text, "Blue 80%");
});

test("the dot slot is as wide as the most ranking point dots the season awards", () => {
  assert.equal(dotSlotWidth(2015), 0);
  assert.equal(dotSlotWidth(2016), 10);
  assert.equal(dotSlotWidth(2024), 10);
  assert.equal(dotSlotWidth(2025), 15);
  assert.equal(dotSlotWidth(2027), 15);
});

test("a 0-0-0 season record is not a record", () => {
  assert.equal(hasSeasonRecord({ wins: 0, losses: 0, ties: 0 }), false);
  assert.equal(hasSeasonRecord(undefined), false);
  assert.equal(hasSeasonRecord({ wins: 0, losses: 0, ties: 1 }), true);
  assert.equal(hasSeasonRecord({ wins: 70, losses: 2, ties: 0 }), true);
});
