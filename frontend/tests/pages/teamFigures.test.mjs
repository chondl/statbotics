// The Summary view and the Compare chart with the team figures part (the season-file
// design, "Pages"; the details' table "Every entry path"): the current-season team page
// reads its team's part after its content is drawn, so the click to the Summary view finds
// it and team/{n} in memory and sends no request; Compare reads the part beside team/{n};
// over files with and without the old fields (`embedded`, `left_out`) the views draw the
// same values; a missing part or row is the status line naming the part. Only the real
// export shows when the part is asked for and what a click sends.
import assert from "node:assert/strict";
import { test } from "node:test";
import { deflateSync } from "node:zlib";

import { SEASON_WIDE_VALUES, T0, stateName } from "./makeFixtures.mjs";
import { DATA_ORIGIN, SITE_ORIGIN, isIconRequest, listed, suite } from "./suite.mjs";

const S = await suite();
// A failure bound only: a passing test never waits it out.
const LIMIT_MS = 20000;
const PART = "team_figures/2027.part=0";
// The event pages' season figures file (read with the team page's event files) is
// another unit's, and left out of the lists here.
const other = (path) => /season_figures\//.test(path);

async function chooseSummary(pg) {
  await pg.page.locator("#react-select-year-select-input").click({ force: true });
  await pg.page.getByText("Summary", { exact: true }).last().click();
  await pg.page.waitForFunction(() => /Years Summary/.test(document.body.innerText), null, { timeout: LIMIT_MS });
  await pg.waitQuiet();
}

// The All Time tab's own team select. The header's search box carries the same id
// (navbar.tsx), and the tab's code loads lazily: until the tab is drawn the search box is
// the only visible element with the id, and text typed there navigates to the team page.
// The tab's select is the one visible in the main column (the This Year tab's is hidden
// once All Time is chosen); waitFor fails if more than one matches.
async function allTimeSelect(pg) {
  await pg.page.getByText("All Time", { exact: true }).click();
  const input = pg.page.locator("#__next .min-h-screen > :nth-child(2) #react-select-team-select-input:visible");
  await input.waitFor({ timeout: LIMIT_MS });
  return input;
}

// A reload whose browser store answers every look before its head start passes, however
// slow the machine. The part is read four frames after content drawn (the collector's two,
// then `afterPaint`'s two), and every read races the store against a timer of the page's
// time (`storeHeadStartMs`, 20 ms for the part): on a loaded machine the main thread, busy
// after the draw, ran the timer before the store's answer, the part was read through the
// index (`manifest`, the versioned part then from the browser's cache) and this test failed
// once in several whole runs. So the page's time is paused through the reload and moved a
// frame at a time; between moves the test waits until the store has answered every look
// begun so far: a readwrite transaction on the store completes only after every transaction
// created before it, and three in turn cover a look begun in an earlier look's answer
// (`peekStored`, then the read). The page's time then runs again until the page is quiet.
// Returns the requests after content drawn (as `listed` takes them).
const FRAME_MS = 16;
const FRAMES = 12;
const storeAnswered = (pg) =>
  pg.page.evaluate(
    () =>
      new Promise((done, failed) => {
        const open = indexedDB.open("keyval-store");
        open.onerror = () => failed(open.error);
        open.onsuccess = () => {
          const db = open.result;
          const tx = db.transaction("keyval", "readwrite");
          tx.oncomplete = () => {
            db.close();
            done();
          };
          tx.onerror = () => failed(tx.error);
          tx.objectStore("keyval").get("test:store-answered");
        };
      })
  );

async function reloadStoreFirst(pg, at) {
  // Frozen at `at` first, so the pause consumes nothing however late it takes hold (pauseAt
  // refuses a time already past); the resume restarts the time from `at` plus the moves.
  await pg.context.clock.setFixedTime(at);
  await pg.context.clock.pauseAt(at);
  const drawn = await pg.load("/team/254", { how: "reload", settle: false });
  const mark = S.data.mark();
  for (let i = 0; i < FRAMES; i += 1) {
    for (let j = 0; j < 3; j += 1) await storeAnswered(pg);
    await pg.context.clock.runFor(FRAME_MS);
  }
  for (let j = 0; j < 3; j += 1) await storeAnswered(pg);
  await pg.context.clock.setSystemTime(at + FRAMES * FRAME_MS);
  await pg.context.clock.resume();
  await pg.waitQuiet();
  const since = S.data.since(mark).map((e) => ({ path: e.path.replace(/\.bin$/, ""), status: e.status }));
  return [...drawn.after, ...since];
}

const summaryText = (pg) =>
  pg.page.evaluate(() => document.querySelector("#__next .min-h-screen > :nth-child(2)")?.textContent ?? "");

const summaries = new Map();

for (const value of SEASON_WIDE_VALUES) {
  test(`current-season team page (${value}): the part after content drawn, the click to the Summary view sends nothing`, async () => {
    const k = (path) => S.fx.keyOf(stateName("A", value), path);
    S.data.use(stateName("A", value));
    const pg = await S.open();
    try {
      const cold = await pg.load("/team/254", { clock: T0 });
      assert.ok(!listed(cold.before).some((p) => p.includes("team_figures/")), "the part was asked before content drawn");
      assert.deepEqual(listed(cold.after, other), [k(PART)], "cold: after content drawn");
      const mark = S.data.mark();
      await chooseSummary(pg);
      assert.deepEqual(S.data.since(mark).map((e) => e.path), [], "the click to the Summary view asked for data");
      const text = await summaryText(pg);
      assert.match(text, /Years Summary/);
      if (summaries.has("summary")) assert.equal(text, summaries.get("summary"), `${value} draws other values`);
      else summaries.set("summary", text);
      // A later load: the stored part, under the season part's windows, inside its minute.
      const inside = await reloadStoreFirst(pg, (await pg.later(0)) + 10_000);
      assert.deepEqual(listed(inside, other), [], "inside the minute: after content drawn");
    } finally {
      await pg.close();
    }
  });

  test(`Compare chart (${value}): the team figures part beside team/{n}, cold; nothing more warm`, async () => {
    const k = (path) => S.fx.keyOf(stateName("A", value), path);
    const partFile = S.fx.partKeyOf(stateName("A", value), 0);
    S.data.use(stateName("A", value));
    const pg = await S.open();
    try {
      // The Compare page has no "content drawn" of its own before a team is chosen.
      await pg.setClock(T0);
      await pg.page.goto(`${SITE_ORIGIN}/compare`, { waitUntil: "load" });
      const input = await allTimeSelect(pg);
      const mark = S.data.mark();
      await input.fill("254");
      await input.press("Enter");
      await pg.page.waitForFunction(() => document.querySelector("svg path") !== null, null, { timeout: LIMIT_MS });
      await pg.waitQuiet();
      const asked = S.data
        .since(mark)
        .map((e) => e.path.replace(/\.bin$/, ""))
        .filter((p) => p !== "manifest" && !isIconRequest(p))
        .sort();
      assert.deepEqual(asked, [partFile, k("team/254"), k(PART)].sort(), "cold");
      // Warm: both stored copies drawn, settled.
      await pg.setClock(await pg.later(61_000));
      await pg.page.reload({ waitUntil: "load" });
      const inputAgain = await allTimeSelect(pg);
      const again = S.data.mark();
      await inputAgain.fill("254");
      await inputAgain.press("Enter");
      await pg.page.waitForFunction(() => document.querySelector("svg path") !== null, null, { timeout: LIMIT_MS });
      await pg.waitQuiet();
      const warm = S.data
        .since(again)
        .map((e) => e.path.replace(/\.bin$/, ""))
        .filter((p) => p !== "manifest" && !isIconRequest(p));
      assert.deepEqual(warm, [], "warm");
      assert.doesNotMatch(await pg.page.innerText("body"), /Could not load/);
    } finally {
      await pg.close();
    }
  });
}

// The Compare chart's status line belongs to the team whose read failed: it goes when that
// team is removed, and when a later choice of it reads it.
test("Compare: the status line of a team whose read failed goes when the team is removed or read again", async () => {
  S.data.use("A.left_out");
  const pg = await S.open();
  let fail = true;
  try {
    await pg.context.route(`${DATA_ORIGIN}/**/team_figures/**`, (route) =>
      fail ? route.fulfill({ status: 404, contentType: "text/html", body: "Not Found" }) : route.continue()
    );
    await pg.setClock(T0);
    await pg.page.goto(`${SITE_ORIGIN}/compare`, { waitUntil: "load" });
    const input = await allTimeSelect(pg);
    const status = () => pg.page.evaluate(() => /Could not load this page's data/.test(document.body.innerText));
    const until = (want) =>
      pg.page.waitForFunction((w) => /Could not load this page's data/.test(document.body.innerText) === w, want, { timeout: LIMIT_MS });
    await input.fill("254");
    await input.press("Enter");
    await until(true);
    // Removed: the status line goes.
    await input.press("Backspace");
    await until(false);
    // Chosen again with the part readable: read, drawn, no status line.
    fail = false;
    await input.fill("254");
    await input.press("Enter");
    await pg.page.waitForFunction(() => document.querySelector("svg path") !== null, null, { timeout: LIMIT_MS });
    await pg.waitQuiet();
    assert.equal(await status(), false);
  } finally {
    await pg.close();
  }
});

// A part with no row for the team (one copy older than the other) is read once more from
// the network; still without it, the status line naming the part. A part that cannot be
// read is the status line naming it. No fallback to team/{n}'s own row.
test("a missing team figures part, or a part without the team's row, is the status line naming the part", async () => {
  const emptyPart = deflateSync(Buffer.from(JSON.stringify({ year: 2027, start: 0, teams: {} })));
  for (const [kind, fulfil, status, asks] of [
    ["missing", { status: 404, contentType: "text/html", body: "Not Found" }, "404", 2],
    ["without the row", { status: 200, contentType: "application/octet-stream", body: emptyPart }, "200", 2],
  ]) {
    S.data.use("A.left_out");
    const pg = await S.open();
    let partAsks = 0;
    try {
      await pg.context.route(`${DATA_ORIGIN}/**/team_figures/**`, (route) => {
        partAsks += 1;
        return route.fulfill(fulfil);
      });
      await pg.load("/team/254", { clock: T0 });
      const report = S.sentry.received((e) => e.tags?.subject === PART, LIMIT_MS + 15000, S.sentry.mark());
      await pg.page.locator("#react-select-year-select-input").click({ force: true });
      await pg.page.getByText("Summary", { exact: true }).last().click();
      const { event } = await report;
      assert.equal(event.tags.status, status, kind);
      assert.match(await pg.page.innerText("body"), /Could not load this page's data/, kind);
      // The team page's read, then the Summary view's: a missing part is read again at the
      // click (a failed read is not kept); a part without the row once more from the network.
      assert.equal(partAsks, asks, kind);
    } finally {
      await pg.close();
    }
  }
});
