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

const TRACE_SJC = "h=127.0.0.1\nloc=US\ncolo=SJC\n";
const CARD = 'a[href^="/event/2027"] > div';

// Opens a page with the clock at T0; the trace answers SJC (the fake site's own trace names
// a data center the table does not hold). `holdTrace`: the trace is answered only when the
// returned release is called.
async function openEvents({ viewport, init, holdTrace = false } = {}) {
  S.data.use("events");
  const pg = await S.open({ context: viewport ? { viewport } : undefined });
  if (init) await pg.context.addInitScript(init);
  let release = () => {};
  const held = new Promise((r) => (release = r));
  await pg.page.route(`${SITE_ORIGIN}/cdn-cgi/trace`, async (route) => {
    if (holdTrace) await held;
    await route.fulfill({ status: 200, contentType: "text/plain", body: TRACE_SJC });
  });
  await pg.setClock(T0);
  const data = [];
  const site = [];
  pg.page.on("request", (req) => {
    const url = req.url();
    if (url.startsWith(DATA_ORIGIN + "/")) data.push(url.slice(DATA_ORIGIN.length + 1));
    else if (url.startsWith(SITE_ORIGIN + "/")) site.push(new URL(url).pathname);
  });
  return { pg, data, site, release };
}

async function cardsDrawn(page) {
  await page.waitForSelector(CARD, { timeout: DRAWN_LIMIT_MS });
  return page.$$eval(CARD, (els) =>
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
    await pg.page.goto(`${SITE_ORIGIN}/events`, { waitUntil: "commit" });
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
    // The data address: the index and the events file, as built; never team_to_events.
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
    // has its Near you cards from the first draw.
    const mark = site.length;
    await pg.page.reload({ waitUntil: "commit" });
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

for (const width of [768, 1280]) {
  test(`a card's label does not change its height at ${width} px`, async () => {
    const { pg, data } = await openEvents({ viewport: { width, height: 900 }, init: FOLLOWER });
    try {
      await pg.page.goto(`${SITE_ORIGIN}/events`, { waitUntil: "commit" });
      const cards = await cardsDrawn(pg.page);
      assert.deepEqual(
        cards.map((c) => [c.key, c.label]),
        [
          ["2027chi", "Following"],
          ["2027sea", "Following"],
          ["2027sj", "Near you"],
          ["2027sac", "Near you"],
          ["2027nyc", "Near you"],
          ["2027tlv", "Near you"],
        ]
      );
      assert.ok(data.includes("v2/team_to_events.e0e0e0.bin"), "team_to_events read for a follower");
      const heights = new Set(cards.map((c) => c.height));
      assert.equal(heights.size, 1, `card heights ${[...heights].join(", ")}`);
      assert.deepEqual(
        cards.filter((c) => c.overflows).map((c) => c.key),
        [],
        "no card's content overflows it"
      );
    } finally {
      await pg.close();
    }
  });
}
