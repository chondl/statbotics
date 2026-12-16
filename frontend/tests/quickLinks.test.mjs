import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { eventLinks, homeWebcast, matchVideo, teamLinks } from "../src/components/quickLinks.ts";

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
      { channel: "aaaaaaaaaaa", date: "2026-04-11" },
      { channel: "bbbbbbbbbbb", date: "2026-04-12" },
      { channel: "ccccccccccc", date: "2026-04-12" },
      { channel: "ddddddddddd", date: null },
    ],
  };
  const w = eventLinks(e, new Date("2026-12-11T16:00:00Z")).find((l) => l.kind === "webcast");
  assert.equal(w.href, "https://www.youtube.com/watch?v=bbbbbbbbbbb");
});

test("a recording's id from the data is used only when it looks like a YouTube id", () => {
  const at = new Date("2026-12-11T16:00:00Z");
  const webcast = (webcasts) =>
    eventLinks({ ...stored("2026cancmp"), webcasts }, at).find((l) => l.kind === "webcast");
  // A value that would change the address's other parts gives no link.
  assert.equal(webcast([{ channel: "abc&list=1#x", date: "2026-04-12" }]), undefined);
  assert.equal(webcast([{ channel: "NQUe8VRXmw/", date: "2026-04-12" }]), undefined);
  assert.equal(webcast([{ channel: "firstinspires", date: "2026-04-12" }]), undefined);
  // A bad last-day value does not hide a good recording of an earlier day.
  assert.equal(
    webcast([
      { channel: "NQUe8VRXmwk", date: "2026-04-11" },
      { channel: "x?y", date: "2026-04-12" },
    ]).href,
    "https://www.youtube.com/watch?v=NQUe8VRXmwk"
  );
  assert.equal(webcast([{ channel: "a-b_C1234z9", date: null }]).href, "https://www.youtube.com/watch?v=a-b_C1234z9");
});

// The home page's event row (spec item 4): a Webcast link when the listing file gives the
// event a webcast; while it is being played, TBA's GameDay viewer with the green dot (item 9).
test("home row webcast: from the listing file's video, live while being played", () => {
  const listing = JSON.parse(
    readFileSync(new URL("./fixtures/home/listing-2026-03-21.json", import.meta.url), "utf8")
  );
  const now = new Date("2026-03-21T17:30:00Z");
  const row = (key, e = listing.events[key]) => homeWebcast(key, { ...e, year: 2026 }, now);
  // Being played, with a webcast.
  assert.deepEqual(row("2026wayak"), { href: "https://www.thebluealliance.com/gameday/2026wayak", live: true });
  // Starts Wed: the event's own webcast address, no dot.
  assert.deepEqual(row("2026tuhc"), { href: "https://www.youtube.com/watch?v=hCPXh9NeeNo", live: false });
  assert.deepEqual(row("2026mxto"), { href: "https://www.twitch.tv/firstinspires27", live: false });
  // No webcast: no link, whether or not it is being played.
  assert.equal(row("2026wayak", { ...listing.events["2026wayak"], video: null }), null);
  assert.equal(row("2026tuhc", { ...listing.events["2026tuhc"], video: null }), null);
  // An address that is not an https webcast on YouTube or Twitch is not linked.
  assert.equal(row("2026tuhc", { ...listing.events["2026tuhc"], video: "javascript:alert(1)" }), null);
  assert.equal(row("2026tuhc", { ...listing.events["2026tuhc"], video: "https://evil.example/www.youtube.com" }), null);
  assert.equal(row("2026tuhc", { ...listing.events["2026tuhc"], video: "http://www.twitch.tv/x" }), null);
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
  // The team page's Summary view (the year menu's -1): the team's page with no year.
  assert.deepEqual(kinds(teamLinks(254, -1)), ["tba https://www.thebluealliance.com/team/254"]);
  // 604B is packed as 604 + (1 << 16).
  assert.deepEqual(kinds(teamLinks(604 + 65536, 2026)), [
    "tba https://www.thebluealliance.com/team/604/2026",
  ]);
});

// A Records match board's Video column: the match's video on YouTube, from the row's
// `video` (the YouTube id the match page embeds); no video, no address.
test("a match's video address on YouTube; none without a video", () => {
  assert.equal(matchVideo("dQw4w9WgXcQ"), "https://www.youtube.com/watch?v=dQw4w9WgXcQ");
  assert.equal(matchVideo("a b&c"), "https://www.youtube.com/watch?v=a%20b%26c");
  assert.equal(matchVideo(null), null);
  assert.equal(matchVideo(undefined), null);
  assert.equal(matchVideo(""), null);
});
