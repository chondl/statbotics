import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  allianceRows,
  formatWinEvent,
  legacyAlliances,
  playoffTabs,
  selectionUnderway,
  waitingLine,
} from "../src/pagesContent/event/[event_id]/playoffState.ts";

const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/event-2026cancmp.json", import.meta.url), "utf8")
);

const q = (n, status = "Completed") => ({ elim: false, status, match_number: n });
const p = (status = "Upcoming") => ({ elim: true, status });
const tabs = (matches, allianceCount, today, endDate = "2026-04-12") =>
  playoffTabs({ matches, allianceCount, today, endDate });

test("tab visibility by moment of the event", () => {
  const quals = [q(1), q(2), q(3)];
  // Qualification matches still being played.
  assert.deepEqual(tabs([q(1), q(2), q(3, "Upcoming")], 0, "2026-04-12"), { alliances: false, playoffs: false });
  // Last qualification match played, no alliance posted yet.
  assert.deepEqual(tabs(quals, 0, "2026-04-12"), { alliances: true, playoffs: true });
  // Some or all alliances posted.
  assert.deepEqual(tabs(quals, 3, "2026-04-12"), { alliances: true, playoffs: true });
  // Schedule posted, during the playoffs, after the event.
  assert.deepEqual(tabs([...quals, p()], 8, "2026-04-12"), { alliances: true, playoffs: true });
  assert.deepEqual(tabs([...quals, p("Completed")], 8, "2026-12-11"), { alliances: true, playoffs: true });
});

test("an event that ended with no playoffs, or with no matches, shows neither tab", () => {
  // 2026catstd: qualification matches only, finished.
  assert.deepEqual(tabs([q(1), q(2)], 0, "2026-12-11", "2026-03-01"), { alliances: false, playoffs: false });
  assert.deepEqual(tabs([], 0, "2026-12-11", "2026-03-01"), { alliances: false, playoffs: false });
  assert.deepEqual(tabs([], 0, "2026-03-01", "2026-03-01"), { alliances: false, playoffs: false });
});

test("events whose alliances are divisions: tabs from the first known alliance", () => {
  assert.deepEqual(tabs([], 0, "2026-05-02", "2026-05-02"), { alliances: false, playoffs: false });
  assert.deepEqual(tabs([], 3, "2026-05-02", "2026-05-02"), { alliances: true, playoffs: true });
});

test("playoffs with no alliance list (2002 to 2009, or a file before the round)", () => {
  assert.deepEqual(tabs([q(1), p("Completed")], 0, "2026-12-11"), { alliances: false, playoffs: true });
});

test("Alliance selection under way only while picks are missing before the playoffs", () => {
  const partial = { complete: false, division: false, list: [{ number: 1, teams: [1690] }] };
  const full = { complete: true, division: false, list: [] };
  assert.equal(selectionUnderway(partial, 10, false), true);
  assert.equal(selectionUnderway(full, 10, false), false);
  assert.equal(selectionUnderway(partial, 10, true), false);
  assert.equal(selectionUnderway({ ...partial, division: true }, 10, false), false);
  // Formats without a completeness flag: under way only when an alliance lacks a pick.
  assert.equal(selectionUnderway(partial, 4, false), true);
  assert.equal(
    selectionUnderway({ complete: false, division: false, list: [{ number: 1, teams: [1, 2, 3] }] }, 4, false),
    false
  );
  assert.equal(selectionUnderway(null, 10, false), false);
});

test("the waiting line counts the bracket's alliances", () => {
  assert.match(waitingLine(10), /^The eight alliances appear here/);
  assert.match(waitingLine(11), /^The four alliances appear here/);
  assert.match(waitingLine(null), /^The eight alliances appear here/);
});

test("Win Event never claims certainty", () => {
  assert.equal(formatWinEvent(0.998), ">99%");
  assert.equal(formatWinEvent(0.995), ">99%");
  assert.equal(formatWinEvent(0.994), "99%");
  assert.equal(formatWinEvent(0.001), "<1%");
  assert.equal(formatWinEvent(0.0099), "<1%");
  assert.equal(formatWinEvent(0.01), "1%");
  assert.equal(formatWinEvent(0.4), "40%");
  assert.equal(formatWinEvent(null), null);
});

const epaOf = (teamEvents) => {
  const out = {};
  for (const te of teamEvents) out[te.team] = te.epa.stats.pre_elim;
  return out;
};

test("alliance rows: EPA after qualifications, Total EPA, a dash for a team never fielded", () => {
  const list = {
    complete: true,
    division: false,
    list: [
      { number: 1, name: "Alliance 1", chip: "A1", teams: [254, 1323, 7777], backup: null, win_event: 0.998, record: { wins: 4, losses: 0, ties: 0 } },
      { number: 3, name: "Alliance 3", chip: "A3", teams: [6036, 3501, 5940], backup: { in: 8, out: 5940 }, win_event: null, record: null },
    ],
  };
  const epa = epaOf(fixture.team_events);
  const rows = allianceRows(list, epa);
  assert.equal(rows[0].label, "1");
  assert.deepEqual(rows[0].teams, [254, 1323, 7777, null]);
  assert.equal(rows[0].epas[3], null);
  assert.equal(rows[0].winEvent, ">99%");
  assert.equal(rows[0].record, "4-0-0");
  // 7777 has no team event here (never fielded): a dash, and 0 in the sum.
  assert.equal(rows[0].epas[2], null);
  assert.equal(rows[0].total, Math.round(epa[254] + epa[1323]));
  // A backup robot called in is Pick 3; Total takes the higher of pick 2 and pick 3.
  assert.deepEqual(rows[1].teams, [6036, 3501, 5940, 8]);
  assert.equal(rows[1].total, Math.round(epa[6036] + epa[3501] + Math.max(epa[5940], epa[8])));
  assert.equal(rows[1].record, null);
  assert.equal(rows[1].winEvent, null);
});

test("a partial list keeps empty cells for picks not yet made", () => {
  const rows = allianceRows(
    { complete: false, division: false, list: [{ number: 1, name: null, chip: "A1", teams: [1690], backup: null, win_event: null, record: null }] },
    { 1690: 293.7 }
  );
  assert.deepEqual(rows[0].teams, [1690, null, null, null]);
  assert.deepEqual(rows[0].epas, [293.7, null, null, null]);
  assert.equal(rows[0].total, 294);
});

test("division alliances: the division's name in the first column, four teams", () => {
  const rows = allianceRows(
    { complete: false, division: true, list: [{ number: 3, name: "Daly", chip: "DAL", teams: [1, 2, 3, 4], backup: null, win_event: null, record: { wins: 2, losses: 2, ties: 0 } }] },
    { 1: 100, 2: 50, 3: 40 }
  );
  assert.equal(rows[0].label, "Daly");
  assert.deepEqual(rows[0].epas, [100, 50, 40, null]);
  assert.equal(rows[0].total, 190);
});

test("a file before the round: alliances from the team events' playoff records", () => {
  const te = (team, alliance, is_captain, wins = 0) => ({
    team,
    record: { elim: { alliance, is_captain, wins, losses: 1, ties: 0, count: wins + 1 } },
  });
  const legacy = legacyAlliances([
    te(9, null, null),
    te(3, "Alliance 2", false),
    te(1, "Alliance 1", true, 4),
    te(2, "Alliance 1", false, 4),
    te(4, "Alliance 2", true, 1),
  ]);
  assert.deepEqual(
    legacy.list.map((a) => [a.number, a.chip, a.teams, a.record]),
    [
      [1, "A1", [1, 2], { wins: 4, losses: 1, ties: 0 }],
      [2, "A2", [4, 3], { wins: 1, losses: 1, ties: 0 }],
    ]
  );
  assert.equal(legacy.division, false);
  assert.equal(legacyAlliances([te(9, null, null)]), null);
  assert.equal(legacyAlliances(undefined), null);
});
