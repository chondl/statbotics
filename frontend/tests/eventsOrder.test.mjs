// The Events order (R3.1, R3.2, R3.3 and leftover 5.2 on the page): the order within each
// event group, as one pure function of the events, the follows, each team's events, the
// reader's place and now.
import assert from "node:assert/strict";
import { test } from "node:test";

import { isBeingPlayed, localDate } from "../src/dates/beingPlayed.ts";
import { followedTeamAt, kmFromPlace } from "../src/home/homeLogic.ts";
import { groupEvents } from "../src/pagesContent/events/groups.ts";
import {
  NEAR_COUNT,
  NEAR_KM,
  NEAR_MILES,
  orderEvents,
  withinNear,
  orderInputsWhenReady,
  trailingOngoing,
  trailingStep,
  trailingWantsIndex,
  trailingWindowOpen,
} from "../src/pagesContent/events/order.ts";

const rule = { isBeingPlayed, localDate };
const CURR = 2027;
// Sat 2027-03-13, noon Pacific.
const NOW = new Date("2027-03-13T20:00:00Z");
const keys = (list) => list.map((e) => e.key);
const season = { year: CURR, currYear: CURR, now: NOW, rule };

// San Jose, as the trace's data center places a reader there.
const SJC = { lat: 37.36, lon: -121.93 };
const at = (lat, lng) => ({ lat, lng });
const PLACES = {
  sj: at(37.33, -121.89), // San Jose
  sac: at(38.58, -121.49), // Sacramento
  la: at(34.05, -118.24), // Los Angeles
  sea: at(47.61, -122.33), // Seattle
  den: at(39.74, -104.99), // Denver
  chi: at(41.88, -87.63), // Chicago
  nyc: at(40.71, -74.01), // New York
  tlv: at(32.09, 34.78), // Tel Aviv
};

const ev = (key, start, end, place, extra = {}) => ({
  key,
  start_date: start,
  end_date: end,
  timezone: "America/Los_Angeles",
  ...(place === null ? { lat: null, lng: null } : place),
  ...extra,
});

// Upcoming events, each a different week, so the base order (soonest first) is clear.
function upcoming() {
  const names = ["tlv", "nyc", "chi", "den", "sea", "la", "sac", "sj"];
  return names.map((n, i) => {
    const d = `2027-04-${String(i + 1).padStart(2, "0")}`;
    return ev(`2027up${n}`, d, d, PLACES[n]);
  });
}

const noInputs = { followTeams: [], followEvents: [], teamEvents: null, place: null };

test("no follows and no place give the base order and no labels", () => {
  const events = upcoming();
  const base = groupEvents(events, NOW, rule);
  const o = orderEvents(events, noInputs, season);
  for (const name of ["Ongoing", "Upcoming", "Completed"]) {
    assert.deepEqual(keys(o.groups[name]), keys(base[name]), name);
  }
  assert.deepEqual(o.labels, {});
});

test("a past season gives the base order, follows and place notwithstanding", () => {
  const events = upcoming();
  const inputs = {
    followTeams: [254],
    followEvents: ["2027upsj"],
    teamEvents: { 254: ["2027upsea"] },
    place: SJC,
  };
  const o = orderEvents(events, inputs, { ...season, year: CURR - 1 });
  assert.deepEqual(keys(o.groups.Upcoming), keys(groupEvents(events, NOW, rule).Upcoming));
  assert.deepEqual(o.labels, {});
});

test("Upcoming: followed teams' events, then followed events, then the nearest, then the base order", () => {
  const events = upcoming();
  const inputs = {
    followTeams: [254, 1678],
    // 2027upden is also a followed team's event: it is placed once, by step 1.
    followEvents: ["2027upchi", "2027upden"],
    teamEvents: { 254: ["2027upnyc", "2027upden"], 1678: ["2027upden"], 9999: ["2027upsj"] },
    place: SJC,
  };
  const o = orderEvents(events, inputs, season);
  assert.deepEqual(keys(o.groups.Upcoming), [
    // step 1, in the base order (soonest first)
    "2027upnyc",
    "2027upden",
    // step 2
    "2027upchi",
    // step 3: the events within 500 miles, nearest first (Seattle, 708 miles, is not)
    "2027upsj",
    "2027upsac",
    "2027upla",
    // the rest in the base order
    "2027uptlv",
    "2027upsea",
  ]);
  assert.equal(new Set(keys(o.groups.Upcoming)).size, events.length, "no event repeated");
  assert.deepEqual(o.labels, {
    "2027upnyc": "Following",
    "2027upden": "Following",
    "2027upchi": "Following",
    "2027upsj": "Near you",
    "2027upsac": "Near you",
    "2027upla": "Near you",
  });
});

test("the threshold: 500 miles, exactly 500 miles in range, a mile more out", () => {
  assert.equal(NEAR_MILES, 500);
  assert.ok(Math.abs(NEAR_KM - 804.672) < 1e-9, String(NEAR_KM));
  assert.equal(withinNear(NEAR_KM), true);
  assert.equal(withinNear(0), true);
  assert.equal(withinNear(NEAR_KM + 1.609344), false);
});

test("an event over 500 miles is never moved up or labelled, even with few in range", () => {
  // Portland is 565 miles from San Jose, Los Angeles 308: one in range, one just over.
  const events = [
    ev("2027uptlv", "2027-04-01", "2027-04-01", PLACES.tlv),
    ev("2027uppdx", "2027-04-02", "2027-04-02", at(45.52, -122.68)),
    ev("2027upla", "2027-04-03", "2027-04-03", PLACES.la),
  ];
  const o = orderEvents(events, { ...noInputs, place: SJC }, season);
  assert.ok(kmFromPlace(SJC, events[1]) > NEAR_KM && kmFromPlace(SJC, events[2]) < NEAR_KM);
  assert.deepEqual(keys(o.groups.Upcoming), ["2027upla", "2027uptlv", "2027uppdx"]);
  assert.deepEqual(o.labels, { "2027upla": "Near you" });
});

test("a whole season with twenty events in range: the nearest 8 labelled, the other twelve in the base order", () => {
  // Twenty events, each a day apart, alternating San Jose and Los Angeles (both in range),
  // after one far event.
  const near = Array.from({ length: 20 }, (_, i) => {
    const d = `2027-05-${String(i + 1).padStart(2, "0")}`;
    return ev(`2027n${String(i).padStart(2, "0")}`, d, d, i % 2 ? PLACES.la : PLACES.sj);
  });
  const events = [ev("2027fartlv", "2027-04-01", "2027-04-01", PLACES.tlv), ...near];
  const o = orderEvents(events, { ...noInputs, place: SJC }, season);
  const order = keys(o.groups.Upcoming);
  assert.equal(NEAR_COUNT, 8);
  // The eight nearest: the ten in San Jose are nearest; ties keep the base order.
  const sj = keys(near.filter((_, i) => i % 2 === 0));
  assert.deepEqual(order.slice(0, 8), sj.slice(0, 8));
  assert.deepEqual(Object.keys(o.labels).sort(), sj.slice(0, 8));
  // The other twelve in range and the far one in the base order, unlabelled.
  const rest = keys(events).filter((k) => !sj.slice(0, 8).includes(k));
  assert.deepEqual(order.slice(8), rest);
});

test("no event within 500 miles: the base order and no Near you", () => {
  const events = upcoming().filter((e) => !["2027upsj", "2027upsac", "2027upla"].includes(e.key));
  const o = orderEvents(events, { ...noInputs, place: SJC }, season);
  assert.deepEqual(keys(o.groups.Upcoming), keys(groupEvents(events, NOW, rule).Upcoming));
  assert.deepEqual(o.labels, {});
});

test("an event without coordinates is never one of the nearest", () => {
  const events = [
    ev("2027upnone", "2027-04-01", "2027-04-01", null),
    ev("2027upsj", "2027-04-02", "2027-04-02", PLACES.sj),
    { key: "2027upmissing", start_date: "2027-04-03", end_date: "2027-04-03" },
  ];
  const o = orderEvents(events, { ...noInputs, place: SJC }, season);
  assert.deepEqual(keys(o.groups.Upcoming), ["2027upsj", "2027upnone", "2027upmissing"]);
  assert.deepEqual(o.labels, { "2027upsj": "Near you" });
});

test("Ongoing: follows first, then the events within 500 miles nearest first, then the rest in the base order", () => {
  // Sat 03-13: all four are being played.
  const events = [
    ev("2027ontlv", "2027-03-12", "2027-03-14", PLACES.tlv, { current_match: 10, epa: { mean: 90 } }),
    ev("2027onnone", "2027-03-12", "2027-03-14", null, { current_match: 10, epa: { mean: 80 } }),
    ev("2027onla", "2027-03-12", "2027-03-14", PLACES.la, { current_match: 0, epa: { mean: 50 } }),
    ev("2027onsj", "2027-03-12", "2027-03-14", PLACES.sj, { current_match: 0, epa: { mean: 40 } }),
    ev("2027onchi", "2027-03-12", "2027-03-14", PLACES.chi, { current_match: 5, epa: { mean: 70 } }),
  ];
  const base = keys(groupEvents(events, NOW, rule).Ongoing);
  assert.deepEqual(base, ["2027ontlv", "2027onnone", "2027onchi", "2027onla", "2027onsj"]);
  const inputs = { ...noInputs, followEvents: ["2027onla"], place: SJC };
  const o = orderEvents(events, inputs, season);
  // Tel Aviv and Chicago are far: no longer ordered by distance, they keep the base order.
  assert.deepEqual(keys(o.groups.Ongoing), [
    "2027onla",
    "2027onsj",
    "2027ontlv",
    "2027onnone",
    "2027onchi",
  ]);
  assert.deepEqual(o.labels, { "2027onla": "Following", "2027onsj": "Near you" });
});

test("place unknown: follows first, every other event in the base order, no Near you", () => {
  const events = upcoming();
  const inputs = { ...noInputs, followEvents: ["2027upsea"] };
  const o = orderEvents(events, inputs, season);
  const base = keys(groupEvents(events, NOW, rule).Upcoming);
  assert.deepEqual(keys(o.groups.Upcoming), ["2027upsea", ...base.filter((k) => k !== "2027upsea")]);
  assert.deepEqual(o.labels, { "2027upsea": "Following" });
});

test("team-events list unreadable (null): the order without the followed-teams step", () => {
  const events = upcoming();
  const inputs = { followTeams: [254], followEvents: ["2027upchi"], teamEvents: null, place: null };
  const o = orderEvents(events, inputs, season);
  assert.equal(keys(o.groups.Upcoming)[0], "2027upchi");
  assert.deepEqual(o.labels, { "2027upchi": "Following" });
});

test("a week filter leaving two events in range: both labelled, the far ones unlabelled in the base order", () => {
  // Filters apply before ordering: the week shown holds Sacramento and Los Angeles and three
  // far events; the San Jose event of another week is not among them.
  const week = ["tlv", "la", "nyc", "sac", "sea"].map((n, i) => ev(`2027w${n}`, `2027-04-0${i + 1}`, `2027-04-0${i + 1}`, PLACES[n]));
  const o = orderEvents(week, { ...noInputs, place: SJC }, season);
  assert.deepEqual(keys(o.groups.Upcoming), ["2027wsac", "2027wla", "2027wtlv", "2027wnyc", "2027wsea"]);
  assert.deepEqual(o.labels, { "2027wsac": "Near you", "2027wla": "Near you" });
});

test("the same inputs give the same order (the page orders once and re-applies on a filter change)", () => {
  const events = upcoming();
  const inputs = { ...noInputs, followEvents: ["2027upden"], place: SJC };
  assert.deepEqual(orderEvents(events, inputs, season), orderEvents(events, inputs, season));
});

test("the shared tests: distance needs a place and both coordinates; registration by team list", () => {
  assert.equal(kmFromPlace(null, PLACES.sj), null);
  assert.equal(kmFromPlace(SJC, { lat: null, lng: null }), null);
  assert.equal(kmFromPlace(SJC, {}), null);
  const km = kmFromPlace(SJC, PLACES.sac);
  assert.ok(km > 100 && km < 200, String(km));
  assert.equal(followedTeamAt([254, 1678], [1678]), true);
  assert.equal(followedTeamAt([254], [1678]), false);
  assert.equal(followedTeamAt([], [1678]), false);
});

test("R3.3: the page orders once the follows, the events file and (for a followed team) team_to_events have answered", () => {
  const base = {
    followReady: true,
    followTeams: [],
    followEvents: ["2027upsj"],
    eventsAnswered: true,
    teamEvents: null,
    place: null,
  };
  // No followed team: team_to_events is not waited for; the place is not waited for.
  assert.deepEqual(orderInputsWhenReady(base), {
    followTeams: [],
    followEvents: ["2027upsj"],
    teamEvents: null,
    place: null,
  });
  assert.equal(orderInputsWhenReady({ ...base, followReady: false }), null);
  assert.equal(orderInputsWhenReady({ ...base, eventsAnswered: false }), null);
  // A followed team: waits for team_to_events, read or failed.
  const follower = { ...base, followTeams: [254] };
  assert.equal(orderInputsWhenReady(follower), null);
  const ok = { status: "ok", data: { teams: { 254: ["2027upsea"] }, unsettled: [] } };
  assert.deepEqual(orderInputsWhenReady({ ...follower, teamEvents: ok }).teamEvents, {
    254: ["2027upsea"],
  });
  const failed = { status: "missing", path: "team_to_events", httpStatus: 503 };
  assert.equal(orderInputsWhenReady({ ...follower, teamEvents: failed }).teamEvents, null);
  // The place known at that moment is used.
  assert.deepEqual(orderInputsWhenReady({ ...base, place: SJC }).place, SJC);
});

// Leftover 5.2 on the page: the trailing season's events being played join Ongoing, read
// only while one of the index's trailing windows holds now.
test("the trailing season's events are read only while a trailing window holds now", () => {
  const t = NOW.getTime();
  assert.equal(trailingWindowOpen({}, t), false);
  assert.equal(trailingWindowOpen({ "2026isios": [t - 10, t] }, t), false);
  assert.equal(trailingWindowOpen({ "2026isios": [t + 1, t + 10] }, t), false);
  assert.equal(trailingWindowOpen({ a: [t + 1, t + 10], "2026isios": [t, t + 1] }, t), true);
});

test("the index is read for the previous season only while it can still be open", () => {
  // The 2026 season closes Mon 2026-12-28 00:00 Pacific (08:00 UTC).
  assert.equal(trailingWantsIndex(Date.parse("2026-12-12T20:00:00Z"), 2027), true);
  assert.equal(trailingWantsIndex(Date.parse("2026-12-28T07:59:59Z"), 2027), true);
  assert.equal(trailingWantsIndex(Date.parse("2026-12-28T08:00:00Z"), 2027), false);
  assert.equal(trailingWantsIndex(NOW.getTime(), 2027), false);
});

test("the previous season's step: from the index read, missing when it failed or lacks its windows", () => {
  const t = NOW.getTime();
  // What the index's read asked for: its status line's report carries it, the index's age
  // above all.
  const read = { address: "manifest.bin", index: { cycle: "2027-03-15T09:00:00+00:00", from: "network" }, retried: false };
  const ok = (data) => ({ status: "ok", data, read });
  assert.deepEqual(trailingStep(ok({ trailing_windows: {} }), t), { kind: "none" });
  assert.deepEqual(trailingStep(ok({ trailing_windows: { "2026isios": [t - 10, t] } }), t), { kind: "none" });
  assert.deepEqual(trailingStep(ok({ trailing_windows: { "2026isios": [t - 10, t + 10] } }), t), { kind: "read" });
  // An index without the field the writer always writes: missing data, never "none".
  assert.deepEqual(trailingStep(ok({}), t), {
    kind: "missing",
    result: { status: "missing", path: "manifest", httpStatus: 200, read },
  });
  // An index that could not be read: its read's result, the status line.
  const failed = { status: "missing", path: "manifest", httpStatus: 503, read: { address: "manifest.bin", index: null, retried: false } };
  assert.deepEqual(trailingStep(failed, t), { kind: "missing", result: failed });
});

test("of the trailing season's events, those being played join Ongoing by the same order", () => {
  const trailing = [
    ev("2026isios", "2027-03-12", "2027-03-14", PLACES.tlv, { timezone: "Asia/Jerusalem" }),
    ev("2026done", "2026-11-01", "2026-11-02", PLACES.sj),
  ];
  const joined = trailingOngoing(trailing, NOW, rule);
  assert.deepEqual(keys(joined), ["2026isios"]);
  const current = [ev("2027onsj", "2027-03-12", "2027-03-14", PLACES.sj)];
  const o = orderEvents([...current, ...joined], { ...noInputs, place: SJC }, season);
  assert.deepEqual(keys(o.groups.Ongoing), ["2027onsj", "2026isios"]);
  assert.deepEqual(keys(o.groups.Completed), []);
});
