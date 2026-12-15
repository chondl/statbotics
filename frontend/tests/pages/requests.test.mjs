// The request-count guard: the exact requests the fake data address receives before
// content drawn, for each page of the fixture seasons, cold, inside the minute and warm
// after the minute (plan, section "Verification"). It shows what no faster test can: that
// the real export, the head script, the store, the browser's own cache and the data
// address together send these requests and no others.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { GONE_TEAM, MARK, T0, T_BEFORE, T_CLOSED } from "./makeFixtures.mjs";
import { DATA_ORIGIN, OUT_DIR, SITE_ORIGIN, analyticsSeen, listed, suite } from "./suite.mjs";

const S = await suite();
const k = (path, state = "A") => S.fx.keyOf(state, path);
const part = (start, state = "A") => S.fx.partKeyOf(state, start);

const SEASON = "team_years/2027";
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
      ],
      inside: [],
      warm: [`live/${SEASON}.part=0`, "manifest", "live/event/2027aaa"],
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
      ],
      inside: [],
      warm: [],
      warmAfter: [`live/${SEASON}.part=0`, "manifest"],
    },
    {
      id: "team-254-2024",
      path: "/team/254/2024",
      // The team-year file holds the team: team/254 is not read (only when the team-year
      // file cannot be read, to tell "no such season" from a missing file).
      ...settled(["manifest", k("team/254/2024")]),
    },
    {
      id: "event-2027aaa",
      path: "/event/2027aaa",
      cold: ["live/event/2027aaa", "manifest"],
      inside: [],
      warm: ["live/event/2027aaa"],
    },
    {
      id: "match-2027aaa_qm1",
      path: "/match/2027aaa_qm1",
      cold: ["live/event/2027aaa", "manifest"],
      inside: [],
      warm: ["live/event/2027aaa"],
    },
    {
      id: "event-2027bbb",
      path: "/event/2027bbb",
      ...settled(["live/event/2027bbb 404", "manifest", k("event/2027bbb")]),
    },
    {
      id: "event-2026ccc",
      path: "/event/2026ccc",
      cold: ["live/event/2026ccc", "manifest"],
      inside: [],
      warm: ["live/event/2026ccc"],
    },
    {
      id: "event-2026ccc-closed",
      path: "/event/2026ccc",
      state: "closed",
      clock: T_CLOSED,
      ...settled(["manifest", k("event/2026ccc", "closed")]),
    },
    {
      id: "event-2024casj",
      path: "/event/2024casj",
      ...settled(["manifest", k("event/2024casj")]),
    },
    {
      id: "match-2024casj_qm1",
      path: "/match/2024casj_qm1",
      ...settled(["manifest", k("event/2024casj")]),
    },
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
        assert.deepEqual(listed(cold.after, exclude), [], `${sc.id} cold: after content drawn`);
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

      const warm = await pg.load(sc.path, { clock: t + 61_000, how: "reload" });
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
      ["live/event/2027aaa 404", "manifest", k("event/2027aaa", "before")].sort(),
      "before the event: a probe"
    );
    await shows("A");

    S.data.use("lagging");
    const lagging = await pg.load("/event/2027aaa", { clock: T0, how: "reload" });
    assert.deepEqual(
      listed(lagging.before),
      ["live/event/2027aaa 404", "manifest", k("event/2027aaa", "lagging")].sort(),
      "unsettled, live copy still 404: asked again, then through the index"
    );
    await shows("B");

    S.data.use("B");
    const live = await pg.load("/event/2027aaa", { clock: T0 + 61_000, how: "reload" });
    assert.deepEqual(listed(live.before), ["live/event/2027aaa"], "unsettled: the live copy");
    await shows("B");
  } finally {
    await pg.close();
  }
});

// A probe adds a request, not a stage (D18): the versioned file's request starts while
// the live copy's answer is still on its way. The fake holds that answer until it has
// received the versioned request (a broken page never sends it, and the wait fails), so
// the test reads the order in which requests start, not how long they took.
const LIMIT_MS = 5000;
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
      ["live/event/2027bbb 404", "manifest", k("event/2027bbb")].sort()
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
    assert.deepEqual(listed(move.before), ["live/event/2027bbb 404", k("event/2027bbb")].sort());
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
      [`live/${SEASON}.part=0`, part(0, "before"), k("team/254", "before"), k("event/2027aaa", "before")].sort()
    );
    // Back to one of the team's events: the page holds it, nothing is asked.
    const back = await pg.inSite("/event/2027aaa");
    assert.deepEqual(listed([...back.before, ...back.after]), []);
  } finally {
    await pg.close();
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
// no host name but 127.0.0.1 resolves in its browser. The site has no analytics script.
const NOT_DATA = [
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
    await pg.page.locator("input#react-select-team-select-input").first().fill("254");
    await pg.page.waitForFunction(() => document.body.innerText.includes("Could not load"), null, {
      timeout: LIMIT_MS,
    });
  } finally {
    await pg.close();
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
