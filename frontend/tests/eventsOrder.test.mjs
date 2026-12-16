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
  orderEvents,
  orderInputsWhenReady,
  trailingOngoing,
  trailingStep,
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
    // step 3: the rest are fewer than 8, so all of them, nearest first
    "2027upsj",
    "2027upsac",
    "2027upla",
    "2027upsea",
    "2027uptlv",
  ]);
  assert.equal(new Set(keys(o.groups.Upcoming)).size, events.length, "no event repeated");
  assert.deepEqual(o.labels, {
    "2027upnyc": "Following",
    "2027upden": "Following",
    "2027upchi": "Following",
    "2027upsj": "Near you",
    "2027upsac": "Near you",
    "2027upla": "Near you",
    "2027upsea": "Near you",
    "2027uptlv": "Near you",
  });
});

test("Upcoming: only the 8 nearest are moved; the rest keep the base order", () => {
  // Twelve events: four far ones first by date, then eight in California and Seattle.
  const far = ["tlv", "nyc", "chi", "den"].map((n, i) =>
    ev(`2027far${n}`, `2027-04-0${i + 1}`, `2027-04-0${i + 1}`, PLACES[n])
  );
  const near = ["sj", "sac", "la", "sea"].flatMap((n, i) => [
    ev(`2027a${n}`, `2027-05-0${i + 1}`, `2027-05-0${i + 1}`, PLACES[n]),
    ev(`2027b${n}`, `2027-05-1${i + 1}`, `2027-05-1${i + 1}`, PLACES[n]),
  ]);
  const events = [...far, ...near];
  const o = orderEvents(events, { ...noInputs, place: SJC }, season);
  const order = keys(o.groups.Upcoming);
  assert.equal(NEAR_COUNT, 8);
  // The eight nearest, nearest first (ties in the base order).
  assert.deepEqual(order.slice(0, 8), [
    "2027asj",
    "2027bsj",
    "2027asac",
    "2027bsac",
    "2027ala",
    "2027bla",
    "2027asea",
    "2027bsea",
  ]);
  // Then the rest in the base order, with no label.
  assert.deepEqual(order.slice(8), ["2027fartlv", "2027farnyc", "2027farchi", "2027farden"]);
  assert.equal(o.labels["2027farden"], undefined);
  assert.equal(Object.keys(o.labels).length, 8);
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

test("Ongoing: follows first, then every other event nearest first, those without coordinates last", () => {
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
  assert.deepEqual(keys(o.groups.Ongoing), [
    "2027onla",
    "2027onsj",
    "2027onchi",
    "2027ontlv",
    "2027onnone",
  ]);
  assert.equal(o.labels["2027onla"], "Following");
  assert.equal(o.labels["2027onsj"], "Near you");
  assert.equal(o.labels["2027onnone"], undefined);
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

test("filters apply before ordering: the 8 nearest are among the events shown", () => {
  const events = upcoming();
  // A filter that leaves out the nearest two: the next ones are nearest.
  const shown = events.filter((e) => e.key !== "2027upsj" && e.key !== "2027upsac");
  const o = orderEvents(shown, { ...noInputs, place: SJC }, season);
  assert.deepEqual(keys(o.groups.Upcoming).slice(0, 2), ["2027upla", "2027upsea"]);
  assert.equal(o.labels["2027upsj"], undefined);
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

// S2 and M2 of the deploy-2 review: the decision uses the index the reader holds once the
// page's reads have answered, never a request of its own.
test("the previous season's step: from the held index, unknown without one, missing without its windows", () => {
  const t = NOW.getTime();
  // No index held: the events file came from the store with no request (as built).
  // What the held index's read asked for (the reader's heldIndex): its status line's report
  // carries it, the index's age above all.
  const read = { address: "manifest.bin", index: { cycle: "2027-03-15T09:00:00+00:00", from: "network" }, retried: false };
  const held = (data) => ({ data, read });
  assert.deepEqual(trailingStep(null, t), { kind: "unknown" });
  assert.deepEqual(trailingStep(held({ trailing_windows: {} }), t), { kind: "none" });
  assert.deepEqual(trailingStep(held({ trailing_windows: { "2026isios": [t - 10, t + 10] } }), t), { kind: "read" });
  // An index without the field the writer always writes: missing data, never "none".
  assert.deepEqual(trailingStep(held({}), t), {
    kind: "missing",
    result: { status: "missing", path: "manifest", httpStatus: 200, read },
  });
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
