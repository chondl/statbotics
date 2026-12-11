import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { isBeingPlayed, localDate } from "../src/dates/beingPlayed.ts";
import {
  GROUP_CUTOFF,
  eventStatusText,
  groupEvents,
  hasShowAll,
  jumpList,
  showAllLabel,
  showingLine,
  shownEvents,
} from "../src/pagesContent/events/groups.ts";

// The 2026 events list as the mirror publishes it, with TBA's time zones
// (tests/fixtures/make_fixtures.py).
const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/events-2026.json", import.meta.url), "utf8")
);
const rule = { isBeingPlayed, localDate };
const keys = (events) => events.map((e) => e.key);

test("Sat 2026-03-21: 38 ongoing, 239 upcoming, 63 completed", () => {
  // Noon Pacific.
  const g = groupEvents(fixture.events, new Date("2026-03-21T19:00:00Z"), rule);
  assert.equal(g.Ongoing.length, 38);
  assert.equal(g.Upcoming.length, 239);
  assert.equal(g.Completed.length, 63);
  assert.equal(g.Ongoing.length + g.Upcoming.length + g.Completed.length, 340);
});

test("orders: upcoming soonest first, completed most recent first", () => {
  const g = groupEvents(fixture.events, new Date("2026-03-21T19:00:00Z"), rule);
  for (let i = 1; i < g.Upcoming.length; i++) {
    assert.ok(g.Upcoming[i - 1].start_date <= g.Upcoming[i].start_date);
  }
  for (let i = 1; i < g.Completed.length; i++) {
    assert.ok(g.Completed[i - 1].end_date >= g.Completed[i].end_date);
  }
  // Last weekend leads, not week 1.
  assert.equal(g.Completed[0].end_date, "2026-03-19");
});

test("ongoing: events playing matches first, then the strongest field", () => {
  const events = [
    {
      key: "a",
      start_date: "2026-03-20",
      end_date: "2026-03-22",
      current_match: 0,
      epa: { mean: 90 },
    },
    {
      key: "b",
      start_date: "2026-03-20",
      end_date: "2026-03-22",
      current_match: 12,
      epa: { mean: 40 },
    },
    {
      key: "c",
      start_date: "2026-03-20",
      end_date: "2026-03-22",
      current_match: 30,
      epa: { mean: 60 },
    },
    {
      key: "d",
      start_date: "2026-03-20",
      end_date: "2026-03-22",
      current_match: 0,
      epa: { mean: 95 },
    },
  ].map((e) => ({ ...e, timezone: "America/New_York" }));
  const g = groupEvents(events, new Date("2026-03-21T19:00:00Z"), rule);
  assert.deepEqual(keys(g.Ongoing), ["c", "b", "d", "a"]);
});

test("ongoing follows the event's own time zone on the evening of its last day", () => {
  // Sun 2026-03-22 20:00 Pacific = Mon 03-23 03:00 UTC: a UTC date test says the
  // Sacramento event is over; in Sacramento it is still the last day.
  const sunEvening = new Date("2026-03-23T03:00:00Z");
  const g = groupEvents(fixture.events, sunEvening, rule);
  assert.ok(keys(g.Ongoing).includes("2026casac"));
  // Thu 2026-03-19 22:30 UTC is already Fri 03-20 in Israel: 2026isde4 has ended.
  const late = groupEvents(fixture.events, new Date("2026-03-19T22:30:00Z"), rule);
  assert.ok(keys(late.Completed).includes("2026isde4"));
  assert.ok(!keys(late.Ongoing).includes("2026isde4"));
});

test("an event without a time zone uses the wide UTC window", () => {
  const e = { key: "x", start_date: "2026-03-22", end_date: "2026-03-24" };
  // 03-21 12:00 UTC: some zone is already on 03-22.
  const g = groupEvents([e], new Date("2026-03-21T12:00:00Z"), rule);
  assert.deepEqual(keys(g.Ongoing), ["x"]);
  const earlier = groupEvents([e], new Date("2026-03-20T12:00:00Z"), rule);
  assert.deepEqual(keys(earlier.Upcoming), ["x"]);
});

test("a group shows 50 until Show all; the buttons read Show all N / Show first 50", () => {
  const list = Array.from({ length: 239 }, (_, i) => i);
  assert.equal(GROUP_CUTOFF, 50);
  assert.equal(shownEvents(list, false).length, 50);
  assert.equal(shownEvents(list, true).length, 239);
  assert.equal(shownEvents(list.slice(0, 38), false).length, 38);
  assert.equal(hasShowAll(239), true);
  assert.equal(hasShowAll(50), false);
  assert.equal(showAllLabel(239, false), "Show all 239");
  assert.equal(showAllLabel(239, true), "Show first 50");
  assert.equal(showingLine(239, "Upcoming"), "Showing 50 of 239 upcoming events");
});

test("the jump list appears with two or more groups", () => {
  assert.deepEqual(jumpList({ Ongoing: 38, Upcoming: 239, Completed: 63 }), [
    { name: "Ongoing", count: 38 },
    { name: "Upcoming", count: 239 },
    { name: "Completed", count: 63 },
  ]);
  assert.deepEqual(jumpList({ Ongoing: 0, Upcoming: 0, Completed: 224 }), []);
  assert.deepEqual(jumpList({ Ongoing: 0, Upcoming: 3, Completed: 1 }), [
    { name: "Upcoming", count: 3 },
    { name: "Completed", count: 1 },
  ]);
});

test("an event's status line uses Playoff wording, also for files written before the round", () => {
  assert.equal(
    eventStatusText({ display_status_str: "Playoffs Ongoing", status_str: "Elims Ongoing" }),
    "Playoffs Ongoing"
  );
  assert.equal(eventStatusText({ status_str: "Elims Ongoing" }), "Playoffs Ongoing");
  assert.equal(eventStatusText({ display_status_str: null, status_str: "Qual 34" }), "Qual 34");
  assert.equal(eventStatusText({}), "");
});
