import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { eventLinks, teamLinks } from "../src/components/quickLinks.ts";

const tba = JSON.parse(readFileSync(new URL("./fixtures/tba-events.json", import.meta.url), "utf8"));

// The event fields contract 1.1 stores from TBA's event object: YouTube webcasts only.
function stored(key) {
  const e = tba.events[key];
  return {
    key: e.key,
    year: e.year,
    start_date: e.start_date,
    end_date: e.end_date,
    timezone: e.timezone,
    first_event_code: e.first_event_code,
    webcasts: (e.webcasts ?? [])
      .filter((w) => w.type === "youtube")
      .map((w) => ({ channel: w.channel, date: w.date ?? null })),
    status: "Completed",
  };
}

const kinds = (links) => links.map((l) => `${l.kind}${l.live ? "*" : ""} ${l.href}`);

test("finished official event: TBA, FIRST and the last day's recording", () => {
  assert.deepEqual(kinds(eventLinks(stored("2026cancmp"), new Date("2026-12-11T16:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026cancmp",
    "first https://frc-events.firstinspires.org/2026/cancmp",
    "webcast https://www.youtube.com/watch?v=NQUe8VRXmwk",
  ]);
});

test("the same event being played: live GameDay", () => {
  // Sun 04-12 13:00 PT.
  assert.deepEqual(kinds(eventLinks(stored("2026cancmp"), new Date("2026-04-12T20:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026cancmp",
    "first https://frc-events.firstinspires.org/2026/cancmp",
    "webcast* https://www.thebluealliance.com/gameday/2026cancmp",
  ]);
});

test("previous season's offseason event being played, no FIRST code", () => {
  // Tue 12-08 00:50 PT is Tue 12-08 10:50 in Israel, the event's last day.
  assert.deepEqual(kinds(eventLinks(stored("2026isios"), new Date("2026-12-08T08:50:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026isios",
    "webcast* https://www.thebluealliance.com/gameday/2026isios",
  ]);
});

test("offseason event with no FIRST code, after the event", () => {
  assert.deepEqual(kinds(eventLinks(stored("2026cc"), new Date("2026-12-11T16:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026cc",
    "webcast https://www.youtube.com/watch?v=mDRbJRKPziE",
  ]);
});

test("Twitch-only event after it ended: no webcast link", () => {
  assert.deepEqual(kinds(eventLinks(stored("2019casj"), new Date("2026-12-11T16:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2019casj",
    "first https://frc-events.firstinspires.org/2019/casj",
  ]);
});

test("before the event: no webcast link", () => {
  assert.deepEqual(kinds(eventLinks(stored("2026cc"), new Date("2026-09-01T16:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026cc",
  ]);
});

test("a file written before the round: TBA, and live while being played", () => {
  const legacy = { key: "2026cancmp", year: 2026, start_date: "2026-04-09", end_date: "2026-04-12", status: "Completed" };
  assert.deepEqual(kinds(eventLinks(legacy, new Date("2026-12-11T16:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026cancmp",
  ]);
  assert.deepEqual(kinds(eventLinks(legacy, new Date("2026-04-12T20:00:00Z"))), [
    "tba https://www.thebluealliance.com/event/2026cancmp",
    "webcast* https://www.thebluealliance.com/gameday/2026cancmp",
  ]);
});

test("several webcasts on the last day: the first listed", () => {
  const e = {
    ...stored("2026cancmp"),
    webcasts: [
      { channel: "a", date: "2026-04-11" },
      { channel: "b", date: "2026-04-12" },
      { channel: "c", date: "2026-04-12" },
      { channel: "d", date: null },
    ],
  };
  const w = eventLinks(e, new Date("2026-12-11T16:00:00Z")).find((l) => l.kind === "webcast");
  assert.equal(w.href, "https://www.youtube.com/watch?v=b");
});

test("team links: FIRST from 2015 on, none for a second robot", () => {
  assert.deepEqual(kinds(teamLinks(254, 2026)), [
    "tba https://www.thebluealliance.com/team/254/2026",
    "first https://frc-events.firstinspires.org/2026/team/254",
  ]);
  assert.deepEqual(kinds(teamLinks(254, 2015)), [
    "tba https://www.thebluealliance.com/team/254/2015",
    "first https://frc-events.firstinspires.org/2015/team/254",
  ]);
  assert.deepEqual(kinds(teamLinks(254, 2014)), ["tba https://www.thebluealliance.com/team/254/2014"]);
  // 604B is packed as 604 + (1 << 16).
  assert.deepEqual(kinds(teamLinks(604 + 65536, 2026)), [
    "tba https://www.thebluealliance.com/team/604/2026",
  ]);
});
