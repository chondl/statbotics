// The request-count guard: the exact requests the fake data address receives before
// content drawn, for each page of the fixture seasons, cold, inside the minute and warm
// after the minute (plan, section "Verification"). It shows what no faster test can: that
// the real export, the head script, the store, the browser's own cache and the data
// address together send these requests and no others.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { test } from "node:test";

import { CONTENT_DRAWN_LIMIT_MS } from "../../src/api/core/contentDrawn.ts";
import { STORE_SILENT_MS } from "../../src/api/core/store.ts";
import { GONE_TEAM, MARK, T0, T_BEFORE } from "./makeFixtures.mjs";
import {
  DATA_ORIGIN,
  OUT_DIR,
  SENTRY_ORIGIN,
  SITE_ORIGIN,
  SITE_RELEASE,
  analyticsSeen,
  listed,
  suite,
} from "./suite.mjs";

const S = await suite();
const k = (path, state = "A") => S.fx.keyOf(state, path);
const part = (start, state = "A") => S.fx.partKeyOf(state, start);

const SEASON = "team_years/2027";
// The current season's season figures file at its live copy, read with its event files.
const SF = "live/season_figures/2027";
const TOP = "team_years/2027.limit=100.metric=epa";

// The Teams page's fetch of the full season's bytes after content drawn (D13) is left out.
const fullSeason = (path) => /^(v2\/team_years\/2027\.|hist\/\d+\/team_years\/2024$)/.test(path);

// Each scenario: address, fixture state, clock of the cold case, whether its page is
// settled (its background check after content drawn is listed too), and the expected
// lists: cold, inside the minute, warm after the minute, and after content drawn on the
// warm case for settled pages.
function scenarios() {
  const settled = (cold, warmAfter = ["manifest"]) => ({ cold, inside: [], warm: [], warmAfter });
  return [
    {
      id: "home",
      path: "/",
      cold: ["home/listing", "home/live"],
      inside: [],
      warm: ["home/listing", "home/live"],
    },
    { id: "teams", path: "/teams", cold: [`live/${TOP}`], inside: [], warm: [`live/${TOP}`] },
    {
      id: "teams-filter",
      path: "/teams?state=CA",
      cold: ["manifest", k(SEASON)],
      inside: [],
      warm: ["manifest"],
    },
    {
      id: "teams-2024",
      path: "/teams?year=2024",
      ...settled(["manifest", k("team_years/2024.limit=100.metric=epa")]),
    },
    {
      id: "team-254",
      path: "/team/254",
      // The season part carries each of its events' windows: 2027aaa (unsettled) is read
      // at its live copy only, 2027bbb (settled) through the index only. One request each,
      // no probe, no 404, no added stage, although the season is open.
      cold: [
        `live/${SEASON}.part=0`,
        "manifest",
        part(0),
        k("team/254"),
        "live/event/2027aaa",
        k("event/2027bbb"),
        // The season figures file, read with the event files (one request for both), at the
        // first one's address; the page does not wait for it.
        "live/season_figures/2027",
      ],
      inside: [],
      warm: [`live/${SEASON}.part=0`, "manifest", "live/event/2027aaa", "live/season_figures/2027"],
    },
    {
      // The current season with no event unsettled at the clock: the season part's
      // windows say every event is settled, so none is probed, and every copy is drawn
      // at once on a later load, team/254 included (so the head script asks nothing).
      id: "team-254-settled",
      path: "/team/254",
      state: "before",
      clock: T_BEFORE,
      cold: [
        `live/${SEASON}.part=0`,
        "manifest",
        part(0, "before"),
        k("team/254", "before"),
        k("event/2027aaa", "before"),
        k("event/2027bbb", "before"),
        k("season_figures/2027", "before"),
      ],
      inside: [],
      warm: [],
      // The team's team figures part, read once the content is drawn (the Summary view's).
      coldAfter: [k("team_figures/2027.part=0", "before")],
      warmAfter: [`live/${SEASON}.part=0`, "manifest"],
    },
    {
      id: "team-254-2024",
      path: "/team/254/2024",
      // The team-year file holds the team: team/254 is not read (only when the team-year
      // file cannot be read, to tell "no such season" from a missing file).
      ...settled(["manifest", k("team/254/2024")]),
    },
    // The event and match pages' paths, with their season figures file, are in
    // seasonFigures.test.mjs, over files with and without the old fields.
  ];
}

for (const sc of scenarios()) {
  test(`requests: ${sc.id}`, async () => {
    const t = sc.clock ?? T0;
    S.data.use(sc.state ?? "A");
    const pg = await S.open();
    try {
      // Only after content drawn, and only on the default Teams view, may the full season
      // be fetched.
      const exclude = sc.id === "teams" || sc.id === "teams-2024" ? fullSeason : undefined;
      const cold = await pg.load(sc.path, { clock: t });
      assert.deepEqual(
        listed(cold.before),
        [...sc.cold].sort(),
        `${sc.id} cold: before content drawn`
      );
      if (sc.warmAfter)
        assert.deepEqual(listed(cold.after, exclude), [...(sc.coldAfter ?? [])].sort(), `${sc.id} cold: after content drawn`);
      // Every request the head script sent is one the page takes: an early read dropped
      // untaken is a request the page did not need (it also leaves the page's own request
      // of the same file to be sent again).
      assert.deepEqual(cold.dropped, [], `${sc.id} cold: early reads not taken`);

      const inside = await pg.load(sc.path, { clock: t + 30_000, how: "reload" });
      assert.deepEqual(
        listed(inside.before),
        [...sc.inside].sort(),
        `${sc.id} inside the minute: before content drawn`
      );
      if (sc.warmAfter)
        assert.deepEqual(
          listed(inside.after, exclude),
          [],
          `${sc.id} inside the minute: after content drawn`
        );
      assert.deepEqual(inside.dropped, [], `${sc.id} inside the minute: early reads not taken`);

      const warm = await pg.load(sc.path, { clock: await pg.later(61_000), how: "reload" });
      assert.deepEqual(
        listed(warm.before),
        [...sc.warm].sort(),
        `${sc.id} warm after the minute: before content drawn`
      );
      assert.deepEqual(warm.dropped, [], `${sc.id} warm after the minute: early reads not taken`);
      if (sc.warmAfter) {
        assert.deepEqual(
          listed(warm.after, exclude),
          [...sc.warmAfter].sort(),
          `${sc.id} warm after the minute: after content drawn`
        );
      }
    } finally {
      await pg.close();
    }
  });
}

// A visitor who opened an event before it started was answered 404 at its live address,
// and the data address tells browsers to keep that 404 for 4 hours. Once the event is
// unsettled the page must still draw current data, first while the live copy still
// answers 404 (not made yet, or a 404 kept at the edge: through the index) and then from
// the live copy. Only a real browser shows what its own cache does with the kept 404.
test("a 404 kept from before an event started never hides current data", async () => {
  const pg = await S.open();
  const shows = async (v) => {
    const all = (await pg.probe()).texts.map((x) => x.text);
    const other = v === "A" ? "B" : "A";
    assert.ok(all.at(-1).includes(MARK[v]), `version ${v} is not on screen`);
    assert.ok(!all.some((x) => x.includes(MARK[other])), `version ${other} was drawn`);
  };
  try {
    S.data.use("before");
    const first = await pg.load("/event/2027aaa", { clock: T_BEFORE });
    assert.deepEqual(
      listed(first.before),
      ["live/event/2027aaa 404", SF, "manifest", k("event/2027aaa", "before")].sort(),
      "before the event: a probe"
    );
    await shows("A");

    S.data.use("lagging");
    const lagging = await pg.load("/event/2027aaa", { clock: T0, how: "reload" });
    assert.deepEqual(
      listed(lagging.before),
      ["live/event/2027aaa 404", SF, "manifest", k("event/2027aaa", "lagging")].sort(),
      "unsettled, live copy still 404: asked again, then through the index"
    );
    await shows("B");

    S.data.use("B");
    const live = await pg.load("/event/2027aaa", { clock: await pg.later(61_000), how: "reload" });
    assert.deepEqual(listed(live.before), ["live/event/2027aaa", SF].sort(), "unsettled: the live copy");
    await shows("B");
  } finally {
    await pg.close();
  }
});

// A probe adds a request, not a stage (D18): the versioned file's request starts while
// the live copy's answer is still on its way. The fake holds that answer until it has
// received the versioned request (a broken page never sends it, and the wait fails), so
// the test reads the order in which requests start, not how long they took.
// A failure bound only: a passing test never waits it out, and a loaded machine (the
// suite was run with the CPU overloaded six to seven times) must not fail on it.
const LIMIT_MS = 20000;
const LIVE_BBB = "live/event/2027bbb.bin";

async function versionedBeforeProbeAnswer(start) {
  const release = S.data.hold(LIVE_BBB);
  const versioned = S.data.received((p) => p === `${k("event/2027bbb")}.bin`, LIMIT_MS);
  const loaded = start();
  try {
    await versioned;
  } finally {
    release();
  }
  const result = await loaded;
  const live = S.data.log.findLast((e) => e.path === LIVE_BBB);
  const ver = S.data.log.findLast((e) => e.path === `${k("event/2027bbb")}.bin`);
  assert.ok(ver.seq < live.answeredSeq, "the versioned request started after the probe's answer");
  return result;
}

test("a probe that gets 404 continues through the index with no added stage: cold", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    const cold = await versionedBeforeProbeAnswer(() =>
      pg.load("/event/2027bbb", { clock: T0 })
    );
    assert.deepEqual(
      listed(cold.before),
      ["live/event/2027bbb 404", SF, "manifest", k("event/2027bbb")].sort()
    );
  } finally {
    await pg.close();
  }
});

test("a probe that gets 404 continues through the index with no added stage: in-site, index held", async () => {
  // From a past-season team page, which holds the index and nothing that dates the event.
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/team/254/2024", { clock: T0 });
    const move = await versionedBeforeProbeAnswer(() => pg.inSite("/event/2027bbb"));
    // The season figures file's probe too asks for its versioned file at once (index held).
    assert.deepEqual(
      listed(move.before),
      ["live/event/2027bbb 404", SF, k("event/2027bbb"), k("season_figures/2027")].sort()
    );
  } finally {
    await pg.close();
  }
});

test("a page holding the season's windows, all closed, probes no event", async () => {
  // State "before" at T_BEFORE: no event of 2027 is unsettled.
  S.data.use("before");
  const pg = await S.open();
  try {
    // An event page first: it holds nothing that dates the event, so it probes it.
    const event = await pg.load("/event/2027bbb", { clock: T_BEFORE });
    assert.ok(listed(event.before).includes("live/event/2027bbb 404"));
    // The team page reads its season part; the team's other event is read through the
    // index beside team/254, with no probe.
    const team = await pg.inSite("/team/254");
    assert.deepEqual(
      listed([...team.before, ...team.after]),
      [
        `live/${SEASON}.part=0`,
        part(0, "before"),
        k("team/254", "before"),
        k("event/2027aaa", "before"),
        // Read with the event file, at its address.
        k("season_figures/2027", "before"),
        // The team's team figures part, once the page has its data (the Summary view's).
        k("team_figures/2027.part=0", "before"),
      ].sort()
    );
    // Back to one of the team's events: the page holds it, nothing is asked.
    const back = await pg.inSite("/event/2027aaa");
    assert.deepEqual(listed([...back.before, ...back.after]), []);
  } finally {
    await pg.close();
  }
});

// The current-season team page reads its team figures part only once its own content is
// drawn and painted, on a click inside a visit too (where the visit's first page has long
// been painted), so the part never competes with the team page's first reads.
test("on a click inside a visit the team figures part is asked after the team page's content is drawn", async () => {
  for (const state of ["A", "A.left_out"]) {
    S.data.use(state);
    const pg = await S.open();
    try {
      await pg.load("/teams", { clock: T0 });
      const team = await pg.inSite("/team/254");
      const part = S.fx.keyOf(state, "team_figures/2027.part=0");
      assert.ok(!listed(team.before).includes(part), `${state}: the part was asked before content drawn`);
      assert.ok(listed(team.after).includes(part), `${state}: the part was not asked after content drawn`);
    } finally {
      await pg.close();
    }
  }
});

test("a past-season team page of a team with no current-season record draws its season", async () => {
  // The fixture holds the team's team-year file and no team/{n}: the page reads only its
  // team-year file, so it draws whatever team/{n} holds. Only a real page shows that it
  // draws, not its status line.
  S.data.use("A");
  const pg = await S.open();
  try {
    const cold = await pg.load(`/team/${GONE_TEAM}/2024`, { clock: T0 });
    const texts = (await pg.probe()).texts.map((x) => x.text);
    assert.ok(texts.at(-1).includes(`Gone Robotics ${MARK.A}`), "the team's season is not on screen");
    assert.ok(!texts.some((x) => x.includes("Could not load")), "the status line was shown");
    assert.deepEqual(
      listed([...cold.before, ...cold.after]),
      ["manifest", k(`team/${GONE_TEAM}/2024`)].sort(),
      "the page reads the index and its team-year file, nothing else"
    );
  } finally {
    await pg.close();
  }
});

test("a listed team whose team/{n} cannot be read shows the status line, not 'Team not found'", async () => {
  // /team/{n} of a team with no current-season row reads team/{n} to find its last season.
  // The fixture lists the team and holds no team/{n}: a missing file, so the status line.
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.setClock(T0);
    await pg.page.goto(`${SITE_ORIGIN}/team/${GONE_TEAM}`, { waitUntil: "commit" });
    const text = await pg.page
      .waitForFunction(
        () => {
          const t = document.body.innerText;
          return /Could not load|not found/i.test(t) ? t : null;
        },
        null,
        { timeout: LIMIT_MS }
      )
      .then((h) => h.jsonValue());
    assert.ok(text.includes("Could not load"), "the status line is not shown");
    assert.ok(!/Team not found/.test(text), "a missing file was shown as 'Team not found'");
  } finally {
    await pg.close();
  }
});

// The export's HTML pages: every page kind the early reads cover.
const HTML_FILES = [
  "index.html",
  "teams.html",
  "_shell/team.html",
  "_shell/team-year.html",
  "_shell/event.html",
  "_shell/match.html",
];

test("the HTML holds the connection hint and the head script", () => {
  for (const file of HTML_FILES) {
    const html = readFileSync(`${OUT_DIR}/${file}`, "utf8");
    const firstNextScript = html.search(/<script[^>]+src="\/_next\//);
    const hint =
      [...html.matchAll(/<link [^>]*>/g)].find(
        (m) =>
          m[0].includes('rel="preconnect"') &&
          m[0].includes(`href="${DATA_ORIGIN}"`) &&
          m[0].includes('crossorigin="anonymous"')
      )?.index ?? -1;
    const inline = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].find((m) =>
      m[1].includes("__statboticsEarly")
    );
    assert.ok(hint >= 0, `${file}: no connection hint to ${DATA_ORIGIN}`);
    assert.ok(inline, `${file}: no head script naming __statboticsEarly`);
    assert.ok(
      hint < firstNextScript && inline.index < firstNextScript,
      `${file}: hint and head script come before Next's scripts`
    );
    assert.ok(
      Buffer.byteLength(inline[1]) <= 1200,
      `${file}: head script is ${Buffer.byteLength(inline[1])} bytes`
    );
  }
});

test("each early read is used, and never requested twice", async () => {
  S.data.use("A");
  for (const path of [
    "/",
    "/teams",
    "/team/254",
    "/event/2027aaa",
    "/event/2027bbb",
    "/teams?year=2024",
  ]) {
    const pg = await S.open();
    try {
      const cold = await pg.load(path, { clock: T0 });
      const all = [...cold.before, ...cold.after].map((i) => i.path);
      const twice = all.filter((p, i) => all.indexOf(p) !== i);
      assert.deepEqual(twice, [], `${path}: requested twice`);
      const early = await pg.page.evaluate(() => window.__statboticsEarly);
      assert.ok(
        early && typeof early === "object",
        `${path}: the head script left no window.__statboticsEarly`
      );
      assert.deepEqual(Object.keys(early), [], `${path}: early reads not taken by the page`);
    } finally {
      await pg.close();
    }
  }
});

test("a semi-warm load within 4 hours sends no document request", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    for (const path of ["/teams", "/team/254", "/event/2024casj"]) {
      await pg.load(path, { clock: T0 });
      await pg.page.goto("about:blank");
      const again = await pg.load(path, { clock: T0 + 3_600_000 });
      const documents = again.site.filter((r) => r.type === "document").map((r) => r.path);
      assert.deepEqual(documents, [], `${path}: document requested again within 4 hours`);
    }
  } finally {
    await pg.close();
  }
});

// Requests a page makes to other addresses that are not reads of data: the robot photos
// from The Blue Alliance (the photo helper in src/utils.tsx), a match's video, and the
// match schedules the Simulation tab reads. None of them reaches anything in the suite:
// no host name but 127.0.0.1 resolves in its browser. The export has no analytics script:
// Cloudflare's Web Analytics beacon is written in by Cloudflare as it serves a page, so the
// suite's site never carries it. Error reports go to the fake Sentry (requirements F13.6).
const NOT_DATA = [
  new RegExp(`^${SENTRY_ORIGIN.replace(/\./g, "\\.")}/api/\\d+/envelope/`),
  /^https:\/\/www\.thebluealliance\.com\/api\/v3\/team\/frc\w+\/media\/\d{4}$/,
  /^https:\/\/www\.youtube\.com\/embed\//,
  /^https:\/\/raw\.githubusercontent\.com\/Team254\/cheesy-arena\/main\/schedules\//,
];

test("no request leaves the two fake addresses", async () => {
  S.data.use("A");
  const paths = [
    "/",
    "/teams",
    "/team/254",
    "/team/254/2024",
    "/event/2027aaa",
    "/match/2027aaa_qm1",
    "/event/2024casj",
  ];
  for (const path of paths) {
    const pg = await S.open();
    try {
      await pg.load(path, { clock: T0 });
      const data = pg.outside.filter((url) => !NOT_DATA.some((re) => re.test(url)));
      assert.deepEqual(data, [], `${path}: requests outside ${DATA_ORIGIN} and ${SITE_ORIGIN}`);
    } finally {
      await pg.close();
    }
  }
});

// The page collector (requirements F13.6). Its script is the chunk of Sentry's library in the
// export, found by the name the library gives itself.
function chunkFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = `${dir}/${name}`;
    if (statSync(p).isDirectory()) out.push(...chunkFiles(p));
    else if (name.endsWith(".js")) out.push(p);
  }
  return out;
}
const COLLECTOR_CHUNKS = chunkFiles(`${OUT_DIR}/_next/static/chunks`)
  .filter((p) => readFileSync(p, "utf8").includes("sentry.javascript.browser"))
  .map((p) => p.slice(OUT_DIR.length));
const isCollector = (path) => COLLECTOR_CHUNKS.includes(path.split("?")[0]);

test("no request for the collector's script starts before content is drawn, and the script comes from the site", async () => {
  // What no unit test can show: that the export splits Sentry's library into its own file
  // of the site, and that the real page asks for it only after its content is drawn.
  assert.ok(COLLECTOR_CHUNKS.length >= 1, "the export has no chunk with Sentry's library");
  S.data.use("A");
  for (const path of ["/", "/teams", "/team/254", "/event/2027aaa", "/events", "/records?year=2026"]) {
    const pg = await S.open();
    try {
      const asked = pg.page.waitForRequest((r) => isCollector(r.url().slice(SITE_ORIGIN.length)), {
        timeout: LIMIT_MS + 15000,
      });
      const c = await pg.load(path, { clock: T0 });
      const req = await asked;
      assert.ok(req.url().startsWith(`${SITE_ORIGIN}/_next/static/`), `${path}: ${req.url()}`);
      assert.deepEqual(c.siteBefore.filter(isCollector), [], `${path}: asked before content drawn`);
      const scripts = pg.outside.filter((u) => !u.startsWith(`${SENTRY_ORIGIN}/api/`) && /sentry/i.test(u));
      assert.deepEqual(scripts, [], `${path}: Sentry's script from elsewhere`);
    } finally {
      await pg.close();
    }
  }
});

// The page's clock is paused through each load below, so the bound (10 s of the page's own
// time) cannot pass however slow the machine; the test then lets the page's time run in
// steps of STEP_MS, the frames that follow a mark, and reads which of the two started the
// collector (data-collector-start, recorded by _app.tsx). Never more than MAX_STEPS steps:
// 5 s of the page's time, half the bound.
const STEP_MS = 100;
const MAX_STEPS = 50;
const collectorStart = (pg) => pg.page.evaluate(() => document.documentElement.dataset.collectorStart ?? null);

async function runUntilStarted(pg) {
  await pg.page.waitForFunction(() => document.readyState === "complete");
  for (let i = 0; i < MAX_STEPS; i += 1) {
    const start = await collectorStart(pg);
    if (start !== null) return start;
    await pg.context.clock.runFor(STEP_MS);
  }
  return collectorStart(pg);
}

// Every page route of the export, by its file under src/pages, at an address of the fixture;
// a page file with no address here fails the test below, so a new page is visited too. The
// team page's two "Team not found" answers that read nothing (a team that is not a number, a
// season outside the seasons) are pages of their own (re-review finding 8).
const ROUTES = {
  "404.tsx": ["/no-such-page"],
  "blog/epa/index.tsx": ["/blog/epa"],
  "blog/index.tsx": ["/blog"],
  "blog/intro/index.tsx": ["/blog/intro"],
  "blog/models/index.tsx": ["/blog/models"],
  "blog/sos/index.tsx": ["/blog/sos"],
  "blog/v2/index.tsx": ["/blog/v2"],
  "compare/index.tsx": ["/compare"],
  "docs/api.tsx": ["/docs/api"],
  "docs/python.tsx": ["/docs/python"],
  "docs/rest.tsx": ["/docs/rest"],
  "event/[event_id].tsx": ["/event/2027aaa"],
  // Another season: its order files at fixed addresses (team_to_events/2026, event_places/2026).
  "events/index.tsx": ["/events", "/events?year=2026"],
  "index.tsx": ["/"],
  "matches/index.tsx": ["/matches"],
  "match/[match_id].tsx": ["/match/2027aaa_qm1"],
  "records/index.tsx": ["/records", "/records?year=2026"],
  // One board of each group: match records, team records, event and region records.
  "records/[board].tsx": [
    "/records/biggest-upsets?year=2026",
    "/records/win-streaks?year=2026",
    "/records/best-team-of-each-region?year=2026",
  ],
  // A season in the query string, as the ship check opens it.
  "teams/index.tsx": ["/teams", "/teams?year=2026"],
  // 19999 (NEW_TEAM): a listed team that has not played a match.
  "team/[team]/index.tsx": ["/team/254", "/team/abc", "/team/19999"],
  "team/[team]/[year].tsx": ["/team/254/2024", "/team/254/1990"],
};

function pageRoutes(dir, rel = "") {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = `${dir}/${name}`;
    const r = rel ? `${rel}/${name}` : name;
    if (statSync(p).isDirectory()) out.push(...pageRoutes(p, r));
    else if (name.endsWith(".tsx") && !/^_(app|document)\.tsx$/.test(name)) out.push(r);
  }
  return out;
}

// React 18's hydration errors as the export's minified React throws them (#418 the HTML
// differs, #419 and #421 a boundary switched to client rendering, #422 and #423 the root
// rendered again on the client, #425 text differs) and as an unminified build words them.
const HYDRATION_ERROR = /Minified React error #(418|419|421|422|423|425)\b|[Hh]ydrat(ion|ing)/;

test("the collector starts because the page marked its content drawn, on every page route, with no hydration error", async () => {
  // Review finding 5 and re-review finding 4: the waits of the tests above outlast the
  // bound, so they pass on a page that never marks. Here the page's time never reaches the
  // bound: "drawn" can only come from the page's <ContentDrawn />. The static check
  // (contentDrawn.test.mjs) is the first net; this shows each page's real content marks.
  const files = pageRoutes(new URL("../../src/pages", import.meta.url).pathname).sort();
  assert.deepEqual(files, Object.keys(ROUTES).sort(), "every page file has its address in ROUTES");
  S.data.use("A");
  // One browser page, a new document per address (the collector, its start and the bound
  // are per document); the page probe knows only the data pages' content, so each address
  // is loaded plainly and read for the start alone.
  const pg = await S.open();
  // Every address is also drawn with no React hydration error: the exported HTML and the
  // browser's first render agree. Hydration ends before the collector starts; the round
  // trip after it delivers the page's events, so each is named by the address it came from.
  const raised = [];
  const hydration = [];
  pg.page.on("pageerror", (e) => HYDRATION_ERROR.test(e.message) && raised.push(e.message.slice(0, 40)));
  pg.page.on("console", (m) => m.type() === "error" && HYDRATION_ERROR.test(m.text()) && raised.push(m.text().slice(0, 40)));
  try {
    await pg.setClock(T0);
    await pg.context.clock.pauseAt(T0 + 1000);
    for (const path of Object.values(ROUTES).flat()) {
      await pg.page.goto(`${SITE_ORIGIN}${path}`, { waitUntil: "load" });
      assert.equal(await runUntilStarted(pg), "drawn", path);
      await pg.page.evaluate(() => 0);
      for (const r of raised.splice(0)) hydration.push(`${path}: ${r}`);
    }
    assert.deepEqual([...new Set(hydration)], [], "hydration errors");
  } finally {
    await pg.close();
  }
});

test("a page whose content never draws starts the collector at the bound, and says so", async () => {
  // The Teams table's file held: the page shows no content, so nothing marks; at the bound
  // of the page's time the collector starts, recorded as "bound".
  S.data.use("A");
  const pg = await S.open();
  const release = S.data.hold(`live/${TOP}.bin`);
  try {
    await pg.setClock(T0);
    await pg.context.clock.pauseAt(T0 + 1000);
    await pg.page.goto(`${SITE_ORIGIN}/teams`, { waitUntil: "load" });
    assert.equal(await runUntilStarted(pg), null, "started before the bound with no content drawn");
    await pg.context.clock.runFor(CONTENT_DRAWN_LIMIT_MS);
    assert.equal(await collectorStart(pg), "bound");
  } finally {
    release();
    await pg.close();
  }
});

test("a second load whose browser store does not answer draws from the network, and reports it", async () => {
  // The blank second load (Tue 12-15 18:20 PT): a settled Teams list stored by the first
  // load, so the head script sends nothing and the page asks the store first. Another tab of
  // the site holds a write on the store, which therefore does not answer. What only a real
  // browser shows: IndexedDB's own locking between two documents, the page drawn from the
  // network once the store's head start has passed (not left blank with no request), and the
  // store-silent report once the page's own time passes STORE_SILENT_MS (the test moves it;
  // no real wait).
  S.data.use("A");
  const pg = await S.open();
  const path = "/teams?year=2024";
  let holder = null;
  let report = null;
  try {
    await pg.load(path, { clock: T0 });
    holder = await pg.context.newPage();
    await holder.goto(`${SITE_ORIGIN}/blog`, { waitUntil: "load" });
    await holder.evaluate(
      () =>
        new Promise((held) => {
          const req = indexedDB.open("keyval-store");
          req.onsuccess = () => {
            const s = req.result.transaction("keyval", "readwrite").objectStore("keyval");
            // Kept open by chained requests until the test lets it go.
            const spin = () => {
              if (!window.__letGo) s.get("held").onsuccess = spin;
            };
            s.put(1, "held").onsuccess = () => {
              held();
              spin();
            };
          };
        })
    );
    const mark = S.sentry.mark();
    report = S.sentry.received((e) => e.tags?.kind === "store-silent", LIMIT_MS + 15000, mark);
    // load() waits for content drawn: before the store had a bound it timed out, nothing drawn.
    const c = await pg.load(path, { how: "reload" });
    // Read through the index (the versioned file may come from the browser's own cache).
    assert.ok(listed(c.before).includes("manifest"), JSON.stringify(c.before));
    assert.ok((await pg.page.locator("table tbody tr").count()) > 0, "the table is drawn");
    // The page's time is moved past STORE_SILENT_MS, then runs on.
    const pageNow = await pg.page.evaluate(() => Date.now());
    await pg.context.clock.pauseAt(pageNow + 500);
    await pg.context.clock.runFor(STORE_SILENT_MS);
    await pg.context.clock.resume();
    const { event } = await report;
    assert.equal(event.tags.subject, "team_years/2024.limit=100.metric=epa");
    assert.equal(event.tags.outcome, "data");
    assert.equal(event.tags.read, "page");
    // A note: a log line, no issue.
    assert.equal(event.type, "log");
    assert.equal(event.level, "warn");
  } finally {
    if (holder) await holder.evaluate(() => (window.__letGo = true)).catch(() => {});
    await report?.catch(() => {});
    await pg.close();
  }
});

test("a read that throws shows the status line, not Loading, and reports the error", async () => {
  // The stored copy is replaced by one whose windows are not pairs, so the read's rule
  // throws. What only a real browser shows: the page's own path from the store to the
  // drawn status line and the collector's report of the error, through the real export.
  S.data.use("A");
  const pg = await S.open();
  const path = "/teams?year=2024";
  const file = "team_years/2024.limit=100.metric=epa";
  let report = null;
  try {
    await pg.load(path, { clock: T0 });
    await pg.page.evaluate(
      (key) =>
        new Promise((done) => {
          const req = indexedDB.open("keyval-store");
          req.onsuccess = () => {
            const tx = req.result.transaction("keyval", "readwrite");
            const s = tx.objectStore("keyval");
            s.get(key).onsuccess = (e) => {
              const rec = e.target.result;
              s.put({ ...rec, data: { ...rec.data, unsettled: [5] } }, key);
            };
            tx.oncomplete = () => done();
          };
        }),
      `v7_${file}`
    );
    const mark = S.sentry.mark();
    report = S.sentry.received((e) => e.tags?.kind === "caught-error", LIMIT_MS + 15000, mark);
    // The probe's "drawn" means data on screen, so the status line is waited for itself.
    await pg.page.reload({ waitUntil: "commit" });
    await pg.page.locator("[role=status]").waitFor({ timeout: LIMIT_MS });
    assert.equal(await pg.page.getByText("Loading data, please wait").count(), 0);
    const { event } = await report;
    assert.equal(event.exception?.values?.[0]?.type, "TypeError");
  } finally {
    await report?.catch(() => {});
    await pg.close();
  }
});

test("the collector waits for the content however long its data takes: the Teams table held", async () => {
  // The Teams page starts its read one draw after the router is ready, so no count of the
  // page's reads tells when its table is drawn. The table's file is held while the page
  // passes idle moments and frames: the order of the collector's request and the table
  // then does not depend on the machine's speed.
  S.data.use("A");
  const pg = await S.open();
  const held = `live/${TOP}.bin`;
  const release = S.data.hold(held);
  const collectorAt = [];
  pg.page.on("request", (r) => {
    if (isCollector(r.url().slice(SITE_ORIGIN.length))) collectorAt.push(r.url());
  });
  let loaded = null;
  try {
    const asked = S.data.received((p) => p === held, LIMIT_MS);
    loaded = pg.load("/teams", { clock: T0 });
    await asked;
    await pg.page.waitForFunction(() => window.next?.router?.isReady === true);
    for (let i = 0; i < 4; i += 1) {
      await pg.page.evaluate(
        () =>
          new Promise((r) => requestIdleCallback(() => requestAnimationFrame(() => requestIdleCallback(() => r()))))
      );
    }
    assert.deepEqual(collectorAt, [], "Sentry's library asked for while the Teams table's file is held");
    release();
    const c = await loaded;
    assert.deepEqual(c.siteBefore.filter(isCollector), [], "asked before content drawn");
  } finally {
    release();
    await loaded?.catch(() => {});
    await pg.close();
  }
});

test("a missing file's status line reaches the fake Sentry with its path", async () => {
  // The fixture lists the team and holds no team/{n}: the page shows the status line.
  S.data.use("A");
  const pg = await S.open();
  const path = `team/${GONE_TEAM}`;
  try {
    const report = S.sentry.received((e) => e.tags?.subject === path, LIMIT_MS + 15000, S.sentry.mark());
    await pg.setClock(T0);
    await pg.page.goto(`${SITE_ORIGIN}/${path}?from=search#top`, { waitUntil: "commit" });
    const { event, cookie } = await report;
    // What Sentry titles the issue by: with no exception and no logentry, the message's first
    // line (the first report, built with the library's defaults, carried a synthetic stack
    // trace and was titled by its top function, `send`).
    assert.equal(event.exception, undefined);
    assert.equal(event.logentry, undefined);
    assert.equal(event.message.split("\n")[0], "Page could not load its data: team/… answered 404");
    assert.equal(event.level, "error");
    // The index's age is read off the page's clock, which runs on from T0.
    assert.match(event.tags.index_age ?? "", /^\d+ min$/);
    assert.deepEqual(event.tags, {
      part: "pages",
      kind: "status-line",
      subject: path,
      status: "404",
      // The query string stays (it names the data shown); the fragment does not.
      page: `/${path}?from=search`,
      // The index names no such file (no address, so no 404 of a file to read again for).
      index_from: "network",
      index_cycle: S.fx.states.A.index.cycle,
      index_age: event.tags.index_age,
      retried: "no",
    });
    assert.doesNotMatch(JSON.stringify(event), /#top/);
    assert.deepEqual(event.fingerprint, ["status-line", "team/…", "404"]);
    assert.equal(event.release, SITE_RELEASE);
    assert.equal(cookie, null);
    assert.equal(event.user, undefined);
  } finally {
    await pg.close();
  }
});

test("the Matches and Records status lines reach the fake Sentry with the file's path and status", async () => {
  // Seeing-ship review, finding 5: these status lines were reported under a path of their
  // own with no status. The fixture holds no Upcoming file and no record file of 2024
  // (404); a past season's Matches page opens the Records page (R4.8), whose address the
  // report names. (The home page's live status line is not drawn at the fixtures' clock,
  // which is before the season: its file and status are tested in home.test.mjs,
  // liveStatusLine.)
  S.data.use("A");
  const cases = [
    { url: "/matches", path: "upcoming_matches.limit=20.metric=predicted_time", status: "404" },
    {
      url: "/matches?year=2024",
      path: "records/2024/matches",
      status: "404",
      page: "/records/highest-scores?year=2024",
    },
  ];
  for (const c of cases) {
    const pg = await S.open();
    try {
      const mark = S.sentry.mark();
      const report = S.sentry.received((e) => e.tags?.subject === c.path, LIMIT_MS + 15000, mark);
      await pg.setClock(T0);
      await pg.page.goto(`${SITE_ORIGIN}${c.url}`, { waitUntil: "commit" });
      const { event } = await report.catch((e) => {
        const got = S.sentry.since(mark).map((r) => r.event.tags ?? r.event.message);
        throw new Error(`${c.url}: ${e.message}; received ${JSON.stringify(got)}`);
      });
      assert.deepEqual(
        [event.tags.subject, event.tags.status, event.tags.page],
        [c.path, c.status, c.page ?? c.url],
        c.url
      );
      assert.match(await pg.page.innerText("body"), /Could not load/, `${c.url}: no status line`);
    } finally {
      await pg.close();
    }
  }
});

test("a robot photo The Blue Alliance does not answer leaves the team page drawn, with no photo and no report", async () => {
  // The robot photo helper (src/utils.tsx) asks The Blue Alliance, which no name resolves to
  // in this browser: the catch in getMediaUrl keeps the page as it is, with no photo, and
  // nothing becomes an uncaught error for the collector.
  S.data.use("A");
  const pg = await S.open();
  const pageErrors = [];
  pg.page.on("pageerror", (e) => pageErrors.push(String(e)));
  try {
    const started = pg.page.waitForRequest((r) => isCollector(r.url().slice(SITE_ORIGIN.length)), {
      timeout: LIMIT_MS + 15000,
    });
    const mark = S.sentry.mark();
    await pg.load("/team/254", { clock: T0 });
    await started;
    assert.ok(
      pg.outside.some((u) => /thebluealliance\.com\/api\/v3\/team\/frc254\/media\//.test(u)),
      "the photo was not asked for"
    );
    // A sentinel error after the collector started: what the page kept before it is sent
    // first, so once the sentinel arrives every earlier report has arrived too.
    await pg.page.evaluate(() => setTimeout(() => Promise.reject(new Error("sentinel"))));
    await S.sentry.received((e) => JSON.stringify(e.exception ?? "").includes("sentinel"), LIMIT_MS);
    const others = S.sentry
      .since(mark)
      .filter((r) => !JSON.stringify(r.event.exception ?? "").includes("sentinel"));
    assert.deepEqual(others.map((r) => r.event.message ?? r.event.exception), [], "reports");
    // The sentinel is itself an unhandled rejection; the browser may report it as a page
    // error before or after this line, so it is left out here.
    assert.deepEqual(pageErrors.filter((e) => !e.includes("sentinel")), []);
    assert.equal(await pg.page.locator('img[src*="imgur"]').count(), 0, "a photo is shown");
    assert.match(await pg.page.innerText("body"), /Worldwide/, "the team page is drawn");
  } finally {
    await pg.close();
  }
});

// A client that answers the index from its own old copy whatever "no-cache" says (a
// crawler's renderer, seen in Sentry on Tue 12-15) resolves files the blob collection has
// deleted. What no faster test can show: that in a real browser over the real export the
// head script's early index, the store and the reader's request at the fresh address reach
// the data address past the browser's own cache, and the page draws the current file with
// no status line and no report.
test("a page given an old copy of the index reads the file the index at a fresh address names, and reports the recovery", async () => {
  const ev = "event/2027bbb";
  S.data.use("collected");
  S.data.clientCopyOfIndex("A");
  assert.notEqual(k(ev, "A"), k(ev, "collected"), "the fixture's two versions differ");
  const pg = await S.open();
  try {
    const started = pg.page.waitForRequest((r) => isCollector(r.url().slice(SITE_ORIGIN.length)), {
      timeout: LIMIT_MS + 15000,
    });
    const mark = S.sentry.mark();
    const c = await pg.load(`/${ev}`, { clock: T0 });
    assert.deepEqual(
      listed(c.before),
      [
        `live/${ev} 404`,
        SF,
        "manifest",
        `${k(ev, "A")} 404`,
        "manifest?fresh",
        k(ev, "collected"),
      ].sort(),
      "the old index, its file's 404, the index at a fresh address, the current file"
    );
    const texts = (await pg.probe()).texts.map((x) => x.text);
    assert.ok(texts.some((x) => x.includes(MARK.B)), "the current version is on screen");
    assert.doesNotMatch(await pg.page.innerText("body"), /Could not load/);
    await started;
    // The note, then a sentinel error after the collector started: once the sentinel
    // arrives, every earlier report has arrived too.
    await S.sentry.received((e) => e.tags?.kind === "stale-index-recovered", LIMIT_MS, mark);
    await pg.page.evaluate(() => setTimeout(() => Promise.reject(new Error("sentinel"))));
    await S.sentry.received((e) => JSON.stringify(e.exception ?? "").includes("sentinel"), LIMIT_MS);
    const others = S.sentry
      .since(mark)
      .filter((r) => !JSON.stringify(r.event.exception ?? "").includes("sentinel"));
    // No status line, and one note (a log line, no issue) saying the page was read through
    // a stale index (re-review finding 2), so a fault that hands browsers an old index is heard.
    assert.deepEqual(
      others.map((r) => [r.event.type, r.event.message, r.event.level, r.event.tags?.kind, r.event.tags?.index_from]),
      [["log", `Page read through a stale index: ${ev} recovered`, "warn", "stale-index-recovered", "network"]],
      "reports"
    );
  } finally {
    await pg.close();
  }
});

// Search reads teams/all and events/all once it is used (F6.1). Only a real page shows
// that the search box, not an empty list, is what the visitor sees when one cannot be read.
test("a missing `teams/all` shows the status line in search", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/teams", { clock: T0 });
    const before = await pg.page.evaluate(() => document.body.innerText);
    assert.ok(!before.includes("Could not load"), "the status line was shown before search was used");
    S.data.fail(`${k("teams/all")}.bin`);
    // The header's search box shown at this width (the header is the layout's first child),
    // by place, not by its id alone.
    await pg.page.locator("#__next .min-h-screen > :nth-child(1) #react-select-team-select-input:visible").fill("254");
    await pg.page.waitForFunction(() => document.body.innerText.includes("Could not load"), null, {
      timeout: LIMIT_MS,
    });
  } finally {
    await pg.close();
  }
});

test("every page's HTML names its release and holds the keeper before Next's scripts", () => {
  for (const file of HTML_FILES) {
    const html = readFileSync(`${OUT_DIR}/${file}`, "utf8");
    assert.ok(html.includes(`<meta name="statbotics-release" content="${SITE_RELEASE}"/>`), `${file}: meta`);
    assert.ok(
      html.includes(`<span class="text-xs">Release <!-- -->${SITE_RELEASE.slice(0, 12)}</span>`) ||
        html.includes(`<span class="text-xs">Release ${SITE_RELEASE.slice(0, 12)}</span>`),
      `${file}: the footer's release`
    );
    const firstNextScript = html.search(/<script[^>]+src="\/_next\//);
    const keeper = html.indexOf("__statbotics_errors");
    assert.ok(keeper >= 0 && keeper < firstNextScript, `${file}: the keeper before Next's scripts`);
  }
});

// F10.1: a stored copy drawn because the data address cannot be read says so, with the
// time of the copy in the browser's own language and time zone. Only a real browser
// shows its own date formatting and its store kept across a reload.
test("the page shows the not-updated line with the date in the browser's language and time zone", async () => {
  S.data.use("A");
  const pg = await S.open({ context: { locale: "en-US", timezoneId: "America/Los_Angeles" } });
  // Fri Dec 11 2026, 7:41 PM in Los Angeles; 2027aaa is unsettled, so a later load asks.
  const at = Date.UTC(2026, 11, 12, 3, 41);
  try {
    await pg.load("/event/2027aaa", { clock: at });
    await pg.context.route(`${DATA_ORIGIN}/**`, (route) => route.abort());
    await pg.setClock(at + 5 * 60_000);
    await pg.page.reload({ waitUntil: "commit" });
    const text = await pg.page
      .waitForFunction(
        () => {
          const t = document.body.innerText;
          return /Could not (update|load)/.test(t) ? t : null;
        },
        null,
        { timeout: LIMIT_MS }
      )
      .then((h) => h.jsonValue());
    assert.match(text, /Could not update this page's data\. Showing a copy from Fri, Dec 11, 7:41\sPM\./);
    assert.ok(!text.includes("Could not load"), "the status line was shown");
    assert.ok(text.includes(MARK.A), "the stored copy is not drawn");
  } finally {
    await pg.close();
  }
});

// Last in the run (requests.test.mjs is the last file): no page any test opened, in any
// file, asked Google Analytics for anything.
test("no page asks Google Analytics for anything", () => {
  assert.deepEqual(analyticsSeen, [], "requests to Google Analytics");
});
