// The first view loads only what it shows: chart code, simulation workers, the header's
// lists, icons and the full season wait until the visitor asks for them. Only a real
// browser over the real export shows which scripts load, which workers start and what is
// parsed.
import assert from "node:assert/strict";
import { test } from "node:test";
import { inflateSync } from "node:zlib";

import { T0 } from "./makeFixtures.mjs";
import { SITE_ORIGIN, suite } from "./suite.mjs";

const S = await suite();
const ACTION_LIMIT_MS = 10000;

// Strings found only in the chart libraries' code.
const CHART_SIGNATURES = [/product="Highcharts"/, /nivo:\["#e8c1a0"/];

// Waits, up to a limit, for a condition the page reaches after an action.
async function until(cond, what) {
  const end = Date.now() + ACTION_LIMIT_MS;
  while (Date.now() < end) {
    if (await cond()) return;
    await new Promise((r) => setTimeout(r, 50));
  }
  assert.fail(`${what} did not happen within ${ACTION_LIMIT_MS} ms`);
}

// Records which loaded scripts of the site hold chart code.
function chartScripts(page) {
  const found = [];
  page.on("response", async (res) => {
    if (res.request().resourceType() !== "script" || !res.url().startsWith(SITE_ORIGIN)) return;
    try {
      const body = (await res.body()).toString("utf8");
      if (CHART_SIGNATURES.some((re) => re.test(body)))
        found.push(res.url().slice(SITE_ORIGIN.length));
    } catch (e) {
      // a response without a body (a redirect) holds no code
    }
  });
  return found;
}

const tab = (page, title) => page.locator("button[data-tab]", { hasText: title }).first();

test("no chart code before a chart tab is opened, and it loads on opening", async () => {
  S.data.use("A");
  for (const path of ["/teams", "/event/2027aaa"]) {
    const pg = await S.open();
    try {
      const found = chartScripts(pg.page);
      await pg.load(path, { clock: T0 });
      assert.deepEqual(found, [], `${path}: chart code loaded before a chart tab was opened`);
      await tab(pg.page, "Bubble Chart").click();
      await until(
        () => found.length > 0,
        `${path}: chart code loading after the Bubble Chart tab was opened`
      );
    } finally {
      await pg.close();
    }
  }
});

// Only the real chart library shows that it hands over its labels' places and keeps the ones
// it is given (the rule itself: tests/bubbleLabels.test.mjs).
test("the bubble chart's labels do not overlap, and those without a place are hidden", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2027aaa", { clock: T0 });
    await tab(pg.page, "Bubble Chart").click();
    await pg.page.waitForSelector(".highcharts-data-label", { state: "attached", timeout: ACTION_LIMIT_MS });
    const seen = await pg.page.evaluate(() => {
      const labels = [...document.querySelectorAll(".highcharts-data-label")];
      const shown = labels
        .filter((l) => Number(l.getAttribute("opacity") ?? 1) > 0)
        .map((l) => l.querySelector("text"))
        .map((t) => ({ team: t.textContent, box: t.getBoundingClientRect() }));
      const overlaps = shown.flatMap((a, i) =>
        shown
          .slice(i + 1)
          .filter(
            ({ box: b }) =>
              a.box.left < b.right && b.left < a.box.right && a.box.top < b.bottom && b.top < a.box.bottom
          )
          .map((b) => `${a.team}/${b.team}`)
      );
      return { labels: labels.length, shown: shown.map((s) => s.team), overlaps };
    });
    assert.deepEqual(seen.overlaps, []);
    assert.ok(seen.shown.length > 0 && seen.shown.length < seen.labels, JSON.stringify(seen));
  } finally {
    await pg.close();
  }
});

test("an event page starts no worker before the Simulation or SOS tab is opened", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2027aaa", { clock: T0 });
    assert.deepEqual(
      (await pg.probe()).workers,
      [],
      "workers started before a tab needing them was opened"
    );
    await tab(pg.page, "Simulation").click();
    await until(
      async () => (await pg.probe()).workers.length > 0,
      "a worker starting with the Simulation tab"
    );
  } finally {
    await pg.close();
  }
});

test("teams/all and events/all are read only once search is used", async () => {
  S.data.use("A");
  const lists = [`${S.fx.keyOf("A", "teams/all")}.bin`, `${S.fx.keyOf("A", "events/all")}.bin`];
  const pg = await S.open();
  try {
    const mark = S.data.mark();
    await pg.load("/team/254", { clock: T0 });
    const read = () => S.data.since(mark).map((e) => e.path);
    assert.deepEqual(
      lists.filter((p) => read().includes(p)),
      [],
      "lists read before search was used"
    );
    // The header's search box shown at this width (the header, the layout's first child,
    // holds one for wide and one for narrow windows); the page's own selects carry ids of
    // the same form, and the Compare chart's the same id.
    await pg.page.locator("#__next .min-h-screen > :nth-child(1) #react-select-team-select-input:visible").click();
    await until(
      () => lists.every((p) => read().includes(p)),
      "teams/all and events/all read once search was used"
    );
  } finally {
    await pg.close();
  }
});

test("no data-URI icon file is read; sheets are", async () => {
  S.data.use("A");
  for (const path of ["/teams", "/event/2027aaa", "/team/254"]) {
    const pg = await S.open();
    try {
      const mark = S.data.mark();
      await pg.load(path, { clock: T0 });
      const read = S.data.since(mark).map((e) => e.path);
      assert.deepEqual(
        read.filter((p) => p.startsWith("icons/")),
        [],
        `${path}: data-URI icon files read`
      );
      assert.ok(
        read.includes("icon_sheets/2027/0.bin"),
        `${path}: the sheet index icon_sheets/2027/0 was not read`
      );
      assert.ok(
        read.some((p) => /^icon_sheets\/2027\/0\.[0-9a-f]{12}\.webp$/.test(p)),
        `${path}: the icon sheet was not read`
      );
    } finally {
      await pg.close();
    }
  }
});

// Only a real browser loads the sheet image behind the CSS and reports its failure.
test("an icon whose sheet image fails to load shows the placeholder tile", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    let sheetAsked = false;
    await pg.page.route(/\/icon_sheets\/.*\.webp$/, (route) => {
      sheetAsked = true;
      return route.abort();
    });
    await pg.load("/teams", { clock: T0 });
    await until(async () => sheetAsked, "the sheet image requested");
    const icons = () =>
      pg.page.$$eval("span[aria-hidden='true'].bg-no-repeat", (spans) =>
        spans.map((s) => [getComputedStyle(s).backgroundColor, getComputedStyle(s).backgroundImage])
      );
    // The fixture sheet holds a white icon and one that is not.
    await until(async () => {
      const all = await icons();
      return (
        all.length > 0 &&
        all.every(([color, image]) => color === "rgb(243, 244, 246)" && image === "none")
      );
    }, "every icon drawn as the placeholder tile");
  } finally {
    await pg.close();
  }
});

test("the full season is not parsed on the default view until an action", async () => {
  S.data.use("A");
  const topKey = `${S.fx.keyOf("A", "team_years/2027.limit=100.metric=epa")}.bin`;
  const topLength = inflateSync(S.fx.states.A.objects.get(topKey).body).toString("utf8").length;
  const pg = await S.open();
  try {
    await pg.load("/teams", { clock: T0 });
    const big = async () => (await pg.probe()).parses.filter((p) => p.length > topLength);
    assert.deepEqual(
      await big(),
      [],
      "a text longer than the top-100 file was parsed before any action"
    );
    await pg.page.locator("thead th", { hasText: /^EPA$/ }).first().click();
    await until(async () => (await big()).length > 0, "the full season parsed after a sort click");
    await pg.waitQuiet();
    assert.equal((await big()).length, 1, "the full season parsed more than once");
  } finally {
    await pg.close();
  }
});

// Only the real page shows that the year without a season is neither asked for nor
// reported as a failed read.
test("the Teams and Events pages say there was no 2021 season, and read no 2021 file", async () => {
  S.data.use("A");
  for (const path of ["/teams?year=2021", "/events?year=2021"]) {
    const pg = await S.open();
    try {
      const asked = [];
      pg.page.on("request", (req) => asked.push(req.url()));
      // Not `load`: it waits for the season's rows, and this year has none.
      await pg.page.goto(SITE_ORIGIN + path);
      const line = pg.page.locator('[role="status"]', { hasText: "There was no 2021 season." });
      await line.waitFor({ timeout: ACTION_LIMIT_MS });
      assert.deepEqual(asked.filter((u) => /2021[^/]*\.bin/.test(u)), [], `${path}: 2021 files asked for`);
    } finally {
      await pg.close();
    }
  }
});
