// The request-count guard: the exact requests the fake data address receives before
// content drawn, for each page of the fixture seasons, cold, inside the minute and warm
// after the minute (plan, section "Verification"). It shows what no faster test can: that
// the real export, the head script, the store, the browser's own cache and the data
// address together send these requests and no others.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { GONE_TEAM, MARK, T0, T_BEFORE, T_CLOSED } from "./makeFixtures.mjs";
import { DATA_ORIGIN, OUT_DIR, SITE_ORIGIN, listed, suite } from "./suite.mjs";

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
      cold: [
        `live/${SEASON}.part=0`,
        "manifest",
        part(0),
        k("team/254"),
        "live/event/2027aaa",
        "live/event/2027bbb 404",
        k("event/2027bbb"),
      ],
      inside: [],
      warm: [`live/${SEASON}.part=0`, "manifest", "live/event/2027aaa"],
    },
    {
      id: "team-254-2024",
      path: "/team/254/2024",
      ...settled(["manifest", part(0), k("team/254"), k("team/254/2024")]),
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

      const warm = await pg.load(sc.path, { clock: t + 61_000, how: "reload" });
      assert.deepEqual(
        listed(warm.before),
        [...sc.warm].sort(),
        `${sc.id} warm after the minute: before content drawn`
      );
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

test("a past-season team page of a team with no current-season record draws its season", async () => {
  // The team has a team-year file and no team/{n}: the pipeline writes team/{n} only for
  // teams of a live season. Only a real page shows that it draws, not its status line.
  S.data.use("A");
  const pg = await S.open();
  try {
    const cold = await pg.load(`/team/${GONE_TEAM}/2024`, { clock: T0 });
    const texts = (await pg.probe()).texts.map((x) => x.text);
    assert.ok(texts.at(-1).includes(`Gone Robotics ${MARK.A}`), "the team's season is not on screen");
    assert.ok(!texts.some((x) => x.includes("Could not load")), "the status line was shown");
    assert.ok(
      listed(cold.before).includes(k(`team/${GONE_TEAM}/2024`)),
      "the team-year file was not read before content drawn"
    );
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

// Requests a page makes to other addresses that are not reads of data: the analytics
// script, the robot photos from The Blue Alliance (the photo helper in src/utils.tsx), a
// match's video, and the match schedules the Simulation tab reads. None of them reaches
// anything in the suite: no host name but 127.0.0.1 resolves in its browser.
const NOT_DATA = [
  /^https:\/\/www\.googletagmanager\.com\/gtag\/js\?/,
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
