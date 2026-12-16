// The Events page's order in a real browser over the real export (design section 3):
// what it requests for a reader with no follows (R3.5), that its first draw does not wait
// for the reader's place, that the place found is kept for the visit (R3.4), and that a
// card's label does not change its height at 768 px and wider (R3.7). The order itself is
// tested in ../eventsOrder.test.mjs; these show what only the page can: which requests the
// export, the store and the browser send together, and how the cards lay out.
import assert from "node:assert/strict";
import { test } from "node:test";
import { deflateSync } from "node:zlib";

import { T0 } from "./makeFixtures.mjs";
import { DATA_ORIGIN, SITE_ORIGIN, suite } from "./suite.mjs";

const S = await suite();
const DRAWN_LIMIT_MS = 20000;
const zip = (obj) => deflateSync(Buffer.from(JSON.stringify(obj)));

// Six 2027 events, all upcoming at T0 (Sat 2026-12-12), soonest first: the base order.
// San Jose and Sacramento are the nearest to a reader served from SJC.
const PLACES = {
  "2027tlv": [32.09, 34.78, "Israel", null],
  "2027nyc": [40.71, -74.01, "USA", "NY"],
  "2027chi": [41.88, -87.63, "USA", "IL"],
  "2027sea": [47.61, -122.33, "USA", "WA"],
  "2027sac": [38.58, -121.49, "USA", "CA"],
  "2027sj": [37.33, -121.89, "USA", "CA"],
};
const KEYS = Object.keys(PLACES);
const EVENTS_FILE = {
  year: { year: 2027 },
  events: KEYS.map((key, i) => {
    const [lat, lng, country, state] = PLACES[key];
    const d = `2027-03-${String(i + 1).padStart(2, "0")}`;
    return {
      key,
      year: 2027,
      name: `Event ${key.slice(4).toUpperCase()}`,
      time: i,
      country,
      state,
      district: null,
      start_date: d,
      end_date: d,
      type: "regional",
      week: 1,
      status: "Upcoming",
      status_str: "Upcoming",
      timezone: "America/Los_Angeles",
      num_teams: 0,
      current_match: 0,
      qual_matches: 0,
      epa: {},
      lat,
      lng,
    };
  }),
};
const TEAM_EVENTS = { teams: { 6238: ["2027chi"] }, unsettled: [] };

// State A with the current season's events file and team_to_events added to the index.
function withEvents() {
  const base = S.fx.states.A;
  const objects = new Map(base.objects);
  const index = structuredClone(base.index);
  const put = (path, data) => {
    const key = `v2/${path}.e0e0e0`;
    objects.set(`${key}.bin`, { body: zip(data), kind: "versioned" });
    index.blobs[path] = key;
  };
  put("events/2027", EVENTS_FILE);
  put("team_to_events", TEAM_EVENTS);
  objects.set("manifest.bin", { body: zip(index), kind: "index" });
  return { objects, index };
}
S.fx.states.events = withEvents();

// Leftover 5.2: one trailing-season event being played at T0 (Sat 2026-12-12) and one
// finished, with the index's trailing window of the first open. `withFile`: the trailing
// season's event list is in the bucket (else the index names none: a failed read).
function withTrailing({ withFile }) {
  const { objects, index } = withEvents();
  const event = (key, start, end, status) => ({
    ...EVENTS_FILE.events[0],
    key,
    year: 2026,
    name: `Event ${key.slice(4).toUpperCase()}`,
    country: "Israel",
    state: null,
    start_date: start,
    end_date: end,
    week: 9,
    status,
    status_str: status,
    timezone: "Asia/Jerusalem",
    lat: null,
    lng: null,
  });
  // The fixtures' own trailing event list is replaced by this test's, or by none.
  delete index.blobs["events/2026"];
  if (withFile) {
    const key = "v2/events/2026.e0e0e0";
    const file = {
      year: { year: 2026 },
      events: [
        event("2026isr", "2026-12-11", "2026-12-13", "Ongoing"),
        event("2026old", "2026-11-01", "2026-11-02", "Completed"),
      ],
    };
    objects.set(`${key}.bin`, { body: zip(file), kind: "versioned" });
    index.blobs["events/2026"] = key;
  }
  index.trailing_windows = { "2026isr": [T0 - 2 * 24 * 3600 * 1000, T0 + 2 * 24 * 3600 * 1000] };
  objects.set("manifest.bin", { body: zip(index), kind: "index" });
  return { objects, index };
}
S.fx.states.trailing = withTrailing({ withFile: true });
S.fx.states.trailingMissing = withTrailing({ withFile: false });

const TRACE_SJC = "h=127.0.0.1\nloc=US\ncolo=SJC\n";
const CARD = 'a[href^="/event/2027"] > div';

// Opens a page with the clock at `clock` (T0 unless given); the trace answers SJC (the fake site's own trace names
// a data center the table does not hold). `holdTrace`: the trace is answered only when the
// returned release is called.
async function openEvents({ viewport, init, holdTrace = false, state = "events", clock = T0 } = {}) {
  S.data.use(state);
  const pg = await S.open({ context: viewport ? { viewport } : undefined });
  if (init) await pg.context.addInitScript(init);
  let release = () => {};
  const held = new Promise((r) => (release = r));
  await pg.page.route(`${SITE_ORIGIN}/cdn-cgi/trace`, async (route) => {
    if (holdTrace) await held;
    await route.fulfill({ status: 200, contentType: "text/plain", body: TRACE_SJC });
  });
  await pg.setClock(clock);
  const data = [];
  const site = [];
  pg.page.on("request", (req) => {
    const url = req.url();
    if (url.startsWith(DATA_ORIGIN + "/")) data.push(url.slice(DATA_ORIGIN.length + 1));
    else if (url.startsWith(SITE_ORIGIN + "/")) site.push(new URL(url).pathname);
  });
  return { pg, data, site, release };
}

async function cardsDrawn(page, card = CARD) {
  await page.waitForSelector(card, { timeout: DRAWN_LIMIT_MS });
  return page.$$eval(card, (els) =>
    els.map((el) => ({
      key: el.parentElement.getAttribute("href").slice("/event/".length),
      label: el.querySelector("[data-card-label]").textContent,
      height: el.getBoundingClientRect().height,
      overflows: el.scrollHeight > el.clientHeight,
    }))
  );
}

const PLACE_REQUESTS = ["/cdn-cgi/trace", "/data/colos.json"];
const isPlaceRequest = (path) => PLACE_REQUESTS.includes(path);

test("no follows: the events file and nothing more; the first draw does not wait for the place", async () => {
  const { pg, data, site, release } = await openEvents({ holdTrace: true });
  try {
    await pg.load("/events", { settle: false });
    // The trace is held: the cards are drawn without it, in the base order, with no label.
    const cards = await cardsDrawn(pg.page);
    assert.deepEqual(
      cards.map((c) => c.key),
      KEYS
    );
    assert.deepEqual(
      cards.map((c) => c.label),
      KEYS.map(() => "")
    );
    release();
    await pg.page.waitForFunction(() => sessionStorage.getItem("statbotics.place.v1") !== null, null, {
      timeout: DRAWN_LIMIT_MS,
    });
    await pg.waitQuiet();
    // The data address: the index and the events file, as built; never team_to_events, and
    // no trailing season's event list, since the index holds no open trailing window (R5.3).
    const files = [...new Set(data.filter((p) => !/^(icons|icon_sheets)\//.test(p)))].sort();
    assert.deepEqual(files, ["manifest.bin", "v2/events/2027.e0e0e0.bin"]);
    // The site address: the two place requests, once each, on this first page of the visit.
    assert.deepEqual(site.filter(isPlaceRequest).sort(), PLACE_REQUESTS.slice().sort());
    // Drawn once: the place that arrived later moved nothing.
    assert.deepEqual(
      (await cardsDrawn(pg.page)).map((c) => c.key),
      KEYS
    );

    // The next page of the visit: the place is kept, so it is not looked up, and the order
    // has its Near you cards from the first draw. The stored events file is current (its
    // windows are all ahead), so the page asks the data address for one file before
    // drawing: the index, since at T0 (December) the previous season can still be open.
    const mark = site.length;
    const repeat = await pg.load("/events", { how: "reload" });
    assert.deepEqual(
      repeat.before.filter((r) => !/^(icons|icon_sheets)\//.test(r.path)),
      [{ path: "manifest", status: 200 }],
      "a repeat visit in December asks for the index alone before drawing"
    );
    const again = await cardsDrawn(pg.page);
    assert.deepEqual(
      again.slice(0, 2).map((c) => [c.key, c.label]),
      [
        ["2027sj", "Near you"],
        ["2027sac", "Near you"],
      ]
    );
    await pg.waitQuiet();
    assert.deepEqual(site.slice(mark).filter(isPlaceRequest), []);
  } finally {
    await pg.close();
  }
});

// A reader who follows team 6238 (at 2027chi) and the event 2027sea, served from SJC.
const FOLLOWER = () => {
  localStorage.setItem(
    "statbotics.follow.v1",
    JSON.stringify({ v: 1, events: ["2027sea"], teams: [6238], rows: {} })
  );
  sessionStorage.setItem("statbotics.place.v1", JSON.stringify({ lat: 37.36, lon: -121.93 }));
};

test("a follower of a team: Following and Near you cards, team_to_events read", async () => {
  const { pg, data } = await openEvents({ init: FOLLOWER });
  try {
    await pg.load("/events", { settle: false });
    const cards = await cardsDrawn(pg.page);
    assert.deepEqual(
      cards.map((c) => [c.key, c.label]),
      [
        ["2027chi", "Following"],
        ["2027sea", "Following"],
        ["2027sj", "Near you"],
        ["2027sac", "Near you"],
        // Over 500 miles away: unlabelled, in the base order.
        ["2027tlv", ""],
        ["2027nyc", ""],
      ]
    );
    assert.ok(data.includes("v2/team_to_events.e0e0e0.bin"), "team_to_events read for a follower");
  } finally {
    await pg.close();
  }
});

// R3.7 needs labelled and unlabelled cards side by side: one followed event and no place
// known (the place lookup is held), so one card reads "Following" and the rest nothing.
const FOLLOWS_ONE_EVENT = () => {
  localStorage.setItem("statbotics.follow.v1", JSON.stringify({ v: 1, events: ["2027sea"], teams: [], rows: {} }));
};

for (const width of [768, 1280]) {
  test(`a card's label does not change its height at ${width} px`, async () => {
    const { pg, release } = await openEvents({
      viewport: { width, height: 900 },
      init: FOLLOWS_ONE_EVENT,
      holdTrace: true,
    });
    try {
      await pg.load("/events", { settle: false });
      const cards = await cardsDrawn(pg.page);
      assert.deepEqual(
        cards.map((c) => [c.key, c.label]),
        [
          ["2027sea", "Following"],
          ["2027tlv", ""],
          ["2027nyc", ""],
          ["2027chi", ""],
          ["2027sac", ""],
          ["2027sj", ""],
        ]
      );
      const heights = new Set(cards.map((c) => c.height));
      assert.equal(heights.size, 1, `card heights ${[...heights].join(", ")}`);
      assert.deepEqual(
        cards.filter((c) => c.overflows).map((c) => c.key),
        [],
        "no card's content overflows it"
      );
    } finally {
      release();
      await pg.close();
    }
  });
}

// Leftover 5.2: while a trailing window holds now, the trailing season's events being played
// are in the Ongoing group; a finished one is not.
test("an open trailing window: the trailing season's event being played is Ongoing", async () => {
  const { pg, data } = await openEvents({ state: "trailing" });
  try {
    await pg.load("/events", { settle: false });
    await pg.page.waitForSelector('a[href="/event/2026isr"]', { timeout: DRAWN_LIMIT_MS });
    const ongoing = await pg.page.$eval("#events-group-ongoing", (h) => h.textContent);
    assert.match(ongoing, /Ongoing Events \(1\)/);
    assert.equal(await pg.page.$('a[href="/event/2026old"]'), null, "a finished trailing event is shown");
    assert.ok(data.includes("v2/events/2026.e0e0e0.bin"), "the trailing season's event list is read");

    // A repeat visit whose events file is current in the store: the page reads the index
    // (one request) and waits for it; the previous season's event list comes from the store,
    // so the event being played is shown from the first draw.
    const repeat = await pg.load("/events", { how: "reload" });
    assert.deepEqual(
      repeat.before.filter((r) => !/^(icons|icon_sheets)\//.test(r.path)),
      [{ path: "manifest", status: 200 }],
      "the repeat visit asks for the index alone before drawing"
    );
    await cardsDrawn(pg.page);
    assert.notEqual(await pg.page.$('a[href="/event/2026isr"]'), null, "the previous season's event being played");
  } finally {
    await pg.close();
  }
});

// After the previous season closes (Mon 2026-12-28 00:00 Pacific) the page reads no index
// for it and does not wait: a repeat visit with a current events file asks for nothing.
test("after the previous season closes: a repeat visit draws with no request", async () => {
  const { pg } = await openEvents({ clock: Date.parse("2027-01-05T20:00:00Z") });
  try {
    await pg.load("/events");
    const repeat = await pg.load("/events", { how: "reload" });
    assert.deepEqual(
      repeat.before.filter((r) => !/^(icons|icon_sheets)\//.test(r.path)),
      [],
      "the repeat visit asked the data address before drawing"
    );
    // The place found on the first visit is kept: the two events in range come first.
    assert.deepEqual(
      (await cardsDrawn(pg.page)).map((c) => c.key),
      ["2027sj", "2027sac", "2027tlv", "2027nyc", "2027chi", "2027sea"]
    );
  } finally {
    await pg.close();
  }
});

test("an open trailing window whose event list cannot be read: the status line", async () => {
  const { pg } = await openEvents({ state: "trailingMissing" });
  try {
    // The page probe takes content drawn from the cards, which this page never draws.
    await pg.page.goto(`${SITE_ORIGIN}/events`, { waitUntil: "commit" });
    await pg.page.waitForSelector('[role="status"]', { timeout: DRAWN_LIMIT_MS });
    assert.match(await pg.page.innerText("body"), /Could not load this page's data/);
    assert.equal(await pg.page.$('a[href^="/event/2027"]'), null, "a reduced view is drawn");
  } finally {
    await pg.close();
  }
});

// Another season (design section 3, "Which file each step reads"): 2026, the trailing season
// at T0, so its two order files carry their windows. Its six events are completed; the base
// order is most recent first: sj, sac, sea, chi, nyc, tlv. Its events file has no
// coordinates; event_places/2026 has them; team_to_events/2026 enters 6238 at 2026chi.
const PAST_KEYS = KEYS.map((k) => k.replace("2027", "2026"));
const PAST_BASE = ["2026sj", "2026sac", "2026sea", "2026chi", "2026nyc", "2026tlv"];
const PAST_WINDOWS = [[Date.UTC(2026, 2, 1) - 14 * 3600 * 1000, Date.UTC(2026, 2, 9, 12)]];
function withPastSeason({ places = true } = {}) {
  const { objects, index } = withEvents();
  const file = {
    year: { year: 2026 },
    events: EVENTS_FILE.events.map((e, i) => {
      const d = `2026-03-${String(i + 1).padStart(2, "0")}`;
      const { lat, lng, ...rest } = e;
      void lat, lng;
      return { ...rest, key: PAST_KEYS[i], year: 2026, start_date: d, end_date: d, status: "Completed", status_str: "Completed" };
    }),
  };
  const key = "v2/events/2026.e0e0e0";
  objects.set(`${key}.bin`, { body: zip(file), kind: "versioned" });
  index.blobs["events/2026"] = key;
  objects.set("team_to_events/2026.bin", {
    body: zip({ teams: { 6238: ["2026chi"], 254: ["2026sj"] }, unsettled: PAST_WINDOWS }),
    kind: "fixed",
  });
  if (places) {
    const map = Object.fromEntries(PAST_KEYS.map((k, i) => [k, PLACES[KEYS[i]].slice(0, 2)]));
    objects.set("event_places/2026.bin", { body: zip({ places: map, unsettled: PAST_WINDOWS }), kind: "fixed" });
  } else {
    objects.delete("event_places/2026.bin");
  }
  objects.set("manifest.bin", { body: zip(index), kind: "index" });
  return { objects, index };
}
S.fx.states.past = withPastSeason();
S.fx.states.pastNoPlaces = withPastSeason({ places: false });

const PAST_CARD = 'a[href^="/event/2026"] > div';
const KEPT_PLACE = () => {
  sessionStorage.setItem("statbotics.place.v1", JSON.stringify({ lat: 37.36, lon: -121.93 }));
};
const FOLLOWS_6238 = () => {
  localStorage.setItem("statbotics.follow.v1", JSON.stringify({ v: 1, events: [], teams: [6238], rows: {} }));
};
const orderFiles = (data) => data.filter((p) => /^(team_to_events|event_places)\//.test(p));

test("another season, a follower of a team: its events first, labelled Following; team_to_events/{year} read, no places file without a place", async () => {
  const { pg, data, release } = await openEvents({ state: "past", init: FOLLOWS_6238, holdTrace: true });
  try {
    await pg.load("/events?year=2026", { settle: false });
    const cards = await cardsDrawn(pg.page, PAST_CARD);
    assert.deepEqual(
      cards.map((c) => [c.key, c.label]),
      [["2026chi", "Following"], ...PAST_BASE.filter((k) => k !== "2026chi").map((k) => [k, ""])]
    );
    assert.deepEqual(orderFiles(data), ["team_to_events/2026.bin"]);
  } finally {
    release();
    await pg.close();
  }
});

test("another season, the place known: the events within 500 miles first, labelled Near you, from event_places/{year}", async () => {
  const { pg, data } = await openEvents({ state: "past", init: KEPT_PLACE });
  try {
    await pg.load("/events?year=2026", { settle: false });
    const cards = await cardsDrawn(pg.page, PAST_CARD);
    assert.deepEqual(
      cards.map((c) => [c.key, c.label]),
      [
        ["2026sj", "Near you"],
        ["2026sac", "Near you"],
        ["2026sea", ""],
        ["2026chi", ""],
        ["2026nyc", ""],
        ["2026tlv", ""],
      ]
    );
    assert.deepEqual(orderFiles(data), ["event_places/2026.bin"]);
  } finally {
    await pg.close();
  }
});

test("another season, no follows and no place: the base order and no new request", async () => {
  const { pg, data, release } = await openEvents({ state: "past", holdTrace: true });
  try {
    await pg.load("/events?year=2026", { settle: false });
    const cards = await cardsDrawn(pg.page, PAST_CARD);
    assert.deepEqual(
      cards.map((c) => [c.key, c.label]),
      PAST_BASE.map((k) => [k, ""])
    );
    // The place found after the order was worked out asks for no places file.
    release();
    await pg.page.waitForFunction(() => sessionStorage.getItem("statbotics.place.v1") !== null, null, {
      timeout: DRAWN_LIMIT_MS,
    });
    await pg.waitQuiet();
    const files = [...new Set(data.filter((p) => !/^(icons|icon_sheets)\//.test(p)))].sort();
    assert.deepEqual(files, ["manifest.bin", "v2/events/2026.e0e0e0.bin"]);
  } finally {
    release();
    await pg.close();
  }
});

test("another season whose places file cannot be read: the status line, reported", async () => {
  const { pg } = await openEvents({ state: "pastNoPlaces", init: KEPT_PLACE });
  const report = S.sentry.received((e) => e.tags?.subject === "event_places/2026", DRAWN_LIMIT_MS, S.sentry.mark());
  try {
    await pg.page.goto(`${SITE_ORIGIN}/events?year=2026`, { waitUntil: "commit" });
    await pg.page.waitForSelector('[role="status"]', { timeout: DRAWN_LIMIT_MS });
    assert.match(await pg.page.innerText("body"), /Could not load this page's data/);
    assert.equal(await pg.page.$('a[href^="/event/2026"]'), null, "a reduced view is drawn");
    const { event } = await report;
    assert.equal(event.tags.kind, "status-line");
    assert.equal(event.tags.status, "404");
  } finally {
    await report.catch(() => {});
    await pg.close();
  }
});
