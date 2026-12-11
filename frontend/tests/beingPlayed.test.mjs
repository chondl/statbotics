import assert from "node:assert/strict";
import { test } from "node:test";

import { isBeingPlayed, isListed, localDate } from "../src/dates/beingPlayed.ts";

// 2026isios, FIRST Israel Off Season: Sun 2026-12-06 to Tue 2026-12-08, Asia/Jerusalem (UTC+2).
const isios = { start_date: "2026-12-06", end_date: "2026-12-08", timezone: "Asia/Jerusalem", year: 2026 };

test("localDate is the calendar date in the zone", () => {
  const t = new Date("2026-12-08T22:30:00Z");
  assert.equal(localDate(t, "Asia/Jerusalem"), "2026-12-09");
  assert.equal(localDate(t, "America/Los_Angeles"), "2026-12-08");
  assert.equal(localDate(t, "UTC"), "2026-12-08");
});

test("being played follows the event's own dates in its time zone", () => {
  assert.equal(isBeingPlayed(isios, new Date("2026-12-05T21:59:00Z")), false, "Sat 23:59 there");
  assert.equal(isBeingPlayed(isios, new Date("2026-12-05T22:00:00Z")), true, "Sun 00:00 there");
  assert.equal(isBeingPlayed(isios, new Date("2026-12-08T21:59:00Z")), true, "Tue 23:59 there");
  assert.equal(isBeingPlayed(isios, new Date("2026-12-08T22:00:00Z")), false, "Wed 00:00 there");
});

test("without a time zone, any zone from UTC-12 to UTC+14 counts", () => {
  const noZone = { start_date: "2026-12-06", end_date: "2026-12-08" };
  assert.equal(isBeingPlayed(noZone, new Date("2026-12-05T10:00:00Z")), true, "already Sun at UTC+14");
  assert.equal(isBeingPlayed(noZone, new Date("2026-12-05T09:59:00Z")), false);
  assert.equal(isBeingPlayed(noZone, new Date("2026-12-09T11:59:00Z")), true, "still Tue at UTC-12");
  assert.equal(isBeingPlayed(noZone, new Date("2026-12-09T12:00:00Z")), false);
  assert.equal(isBeingPlayed({ ...noZone, timezone: null }, new Date("2026-12-09T11:59:00Z")), true);
});

test("listed: current season, being played or starting within four days", () => {
  const t = new Date("2026-12-02T12:00:00Z"); // Wed 12-02 there
  assert.equal(isListed(isios, t, 2026), true, "starts in four days");
  assert.equal(isListed(isios, new Date("2026-12-01T12:00:00Z"), 2026), false, "five days out");
  assert.equal(isListed(isios, new Date("2026-12-07T12:00:00Z"), 2026), true, "being played");
  assert.equal(isListed(isios, new Date("2026-12-09T12:00:00Z"), 2026), false, "over");
  assert.equal(isListed(isios, new Date("2026-12-07T12:00:00Z"), 2027), false, "not the current season");
});
