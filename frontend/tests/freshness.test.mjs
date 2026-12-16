import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import {
  FRESH_MS,
  SETTLED_UNTIL,
  currentUntil,
  eventWindow,
  isFresh,
  isLiveYearAt,
  nextUnsettledFrom,
  seasonWindows,
  trailingCloseMs,
} from "../src/api/core/freshness.ts";
import { LACKS_WINDOWS, seasonEventsFreshness, windowsOf } from "../src/api/core/store.ts";
import { teamEventsFreshness } from "../src/api/core/teamEvents.ts";

// The vectors the backend's test_freshness.py checks too.
const vectors = JSON.parse(
  readFileSync(new URL("../../backend/tests/data/freshness_vectors.json", import.meta.url), "utf8")
);

// Season windows built the way a season-wide file's `unsettled` field is (contract 2.2).
const mergeWindows = (events) =>
  seasonWindows(events.map(([start_date, end_date]) => ({ start_date, end_date })));

test("event windows match the shared vectors", () => {
  for (const v of vectors.event_windows) {
    const w = eventWindow(v.start_date, v.end_date);
    assert.deepEqual(w, v.window);
    for (const [now, unsettled] of v.at) assert.equal(isFresh([w], now), unsettled, String(now));
  }
});

test("team_to_events takes the same freshness as the season's events file (R3.6)", () => {
  for (const v of vectors.team_to_events) {
    const eventsFile = { events: v.events.map(([start_date, end_date]) => ({ start_date, end_date })) };
    const teamEvents = { teams: { 254: ["2027e0"] }, unsettled: v.unsettled };
    const fromEvents = windowsOf(seasonEventsFreshness, eventsFile);
    assert.deepEqual(fromEvents, v.unsettled);
    assert.deepEqual(windowsOf(teamEventsFreshness, teamEvents), fromEvents);
    // Without its windows the file is missing data, as every season-wide file is.
    assert.equal(windowsOf(teamEventsFreshness, { teams: {} }), LACKS_WINDOWS);
  }
});

test("season windows and next unsettled from match the shared vectors", () => {
  for (const v of vectors.season_windows) {
    assert.deepEqual(mergeWindows(v.events), v.windows);
    for (const [now, next] of v.next_from) assert.equal(nextUnsettledFrom(v.windows, now), next);
  }
});

test("trailing close instants match the shared vectors", () => {
  for (const v of vectors.trailing_close) assert.equal(trailingCloseMs(v.year), v.close_ms);
});

test("live years match the shared vectors", () => {
  for (const v of vectors.live_year_at) {
    assert.equal(isLiveYearAt(v.year, v.curr_year, v.now), v.live, JSON.stringify(v));
  }
});

test("malformed dates are fresh", () => {
  for (const [s, e] of [
    [null, "2027-03-07"],
    ["2027-03-05", undefined],
    ["", "2027-03-07"],
    ["2027-3-5", "2027-03-07"],
    ["2027-02-30", "2027-03-07"],
    ["2027-03-05T00:00", "2027-03-07"],
    ["soon", "later"],
  ]) {
    assert.equal(eventWindow(s, e), null, `${s} ${e}`);
  }
  assert.equal(isFresh(null, 0), true);
  assert.equal(currentUntil(null, 1000, 2000), 1000 + FRESH_MS);
});

test("currentUntil: fresh → fetchedAt + 60 000, settled → next unsettled from or SETTLED_UNTIL", () => {
  const h = 3_600_000;
  const ws = [
    [10 * h, 20 * h],
    [50 * h, 60 * h],
  ];
  // Fresh at now: one minute from when it was read.
  assert.equal(currentUntil(ws, 15 * h, 15 * h), 15 * h + FRESH_MS);
  // Settled at now: until the next window opens.
  assert.equal(currentUntil(ws, 25 * h, 25 * h), 50 * h);
  assert.equal(currentUntil(ws, h, h), 10 * h);
  // Settled, no window ahead.
  assert.equal(currentUntil(ws, 70 * h, 70 * h), SETTLED_UNTIL);
  assert.equal(currentUntil([], 70 * h, 70 * h), SETTLED_UNTIL);
  // A copy read while settled is past its current until once a window opens.
  assert.ok(currentUntil(ws, h, 12 * h) < 12 * h);
  // A settled copy checked before the last window that closed (inside it, or before it
  // opened) is already expired; checked at or after its end, it is current.
  assert.ok(currentUntil(ws, 15 * h, 25 * h) < 25 * h);
  assert.ok(currentUntil(ws, h, 25 * h) < 25 * h);
  assert.equal(currentUntil(ws, 20 * h, 25 * h), 50 * h);
  assert.ok(currentUntil(ws, 30 * h, 70 * h) < 70 * h);
  assert.equal(currentUntil(ws, 60 * h, 70 * h), SETTLED_UNTIL);
  assert.equal(isFresh(ws, 20 * h - 1), true);
  assert.equal(isFresh(ws, 20 * h), false);
  assert.equal(nextUnsettledFrom(ws, 10 * h), 50 * h);
});
