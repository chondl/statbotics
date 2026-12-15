// The Records page in a real browser over the real export (R4.10, R4.11): each view draws
// from its one record file, and no board scrolls sideways on a 390 px phone. What this
// shows that no unit test can: the export's shell and rewrite serve /records/{board}, the
// page reads its file at the fixed address the reader gives it, and the laid-out page fits
// the phone's width.
//
// The record files are not yet in the declared list (they join it with the change that
// links the page), so the fixture states do not hold them: this file adds the made-up
// files of tests/fixtures/records/ to state A at the fixed addresses.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { deflateSync } from "node:zlib";

import { BOARDS } from "../../src/pagesContent/records/boards.ts";
import { PHONE, SITE_ORIGIN, suite } from "./suite.mjs";

const S = await suite();
const LIMIT_MS = 15000;

const FILES = {
  "records/2026/holders": "records-2026-holders",
  "records/2026/matches": "records-2026-matches",
  "records/2026/teams": "records-2026-teams",
  "records/2026/teams_full": "records-2026-teams_full",
  "records/2026/regions": "records-2026-regions",
  "records/all/teams": "records-all-teams",
  "records/all/teams_full": "records-all-teams_full",
  "records/2027/holders": "records-2027-holders",
};
for (const [path, name] of Object.entries(FILES)) {
  const json = readFileSync(new URL(`../fixtures/records/${name}.json`, import.meta.url));
  S.fx.states.A.objects.set(`${path}.bin`, { body: deflateSync(json), kind: "fixed" });
}

// Opens an address and waits until the view's data is on screen (the page's content-drawn
// attribute). Returns the record files the data address was asked for meanwhile.
async function open(pg, path) {
  const mark = S.data.mark();
  await pg.page.goto(SITE_ORIGIN + path, { waitUntil: "commit" });
  await pg.page.waitForSelector("[data-records-drawn]", { timeout: LIMIT_MS });
  return recordReads(mark);
}

const recordReads = (mark) =>
  S.data
    .since(mark)
    .map((e) => e.path.replace(/\.bin$/, ""))
    .filter((p) => p.startsWith("records/"))
    .sort();

const text = (pg) => pg.page.evaluate(() => document.querySelector("[data-records-drawn]").textContent);

test("the All records view draws every board's holder from one file", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    assert.deepEqual(await open(pg, "/records?year=2026"), ["records/2026/holders"]);
    const t = await text(pg);
    for (const b of BOARDS) assert.ok(t.includes(b.title), b.title);
    for (const g of ["Match records", "Team records", "Event and region records"]) assert.ok(t.includes(g), g);
  } finally {
    await pg.close();
  }
});

test("a season with no match played: the edge line, and no auto, teleop or endgame board", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    // No year in the address: the current season, written back into the address.
    assert.deepEqual(await open(pg, "/records"), ["records/2027/holders"]);
    const t = await text(pg);
    assert.ok(t.includes("No matches played yet in 2027"));
    assert.ok(!t.includes("Highest auto scores"));
    assert.equal(new URL(pg.page.url()).search, "?year=2027");
  } finally {
    await pg.close();
  }
});

test("one board of each group draws from its one file", async () => {
  S.data.use("A");
  for (const [path, file, shows] of [
    ["/records/biggest-upsets?year=2026", "records/2026/matches", "Showing 10 of 30."],
    // The line's total is the ranking's count from the first-30 file.
    ["/records/win-rate-against-expectation?year=2026", "records/2026/teams", "Showing 10 of 31."],
    // With a region, the file of every qualifying team, and never the first-30 file too.
    ["/records/win-streaks?year=2026&state=MI", "records/2026/teams_full", "Showing "],
    ["/records/most-unpredictable-events?year=2026", "records/2026/regions", "Showing 10 of 14."],
    ["/records/win-streaks?year=all", "records/all/teams", "Showing 10 of 15."],
  ]) {
    const pg = await S.open();
    try {
      assert.deepEqual(await open(pg, path), [file], path);
      assert.ok((await text(pg)).includes(shows), `${path}: ${shows}`);
    } finally {
      await pg.close();
    }
  }
});

test("no board scrolls sideways on a 390 px phone", async () => {
  S.data.use("A");
  const pg = await S.open({ context: PHONE });
  try {
    await open(pg, "/records?year=2026");
    const fits = () =>
      pg.page.evaluate(() => {
        const doc = document.documentElement;
        const drawn = document.querySelector("[data-records-drawn]");
        return { page: doc.scrollWidth <= doc.clientWidth, board: drawn.scrollWidth <= drawn.clientWidth, width: doc.clientWidth };
      });
    assert.deepEqual(await fits(), { page: true, board: true, width: 390 }, "/records");
    for (const b of BOARDS) {
      await pg.page.evaluate((href) => window.next.router.push(href), `/records/${b.slug}?year=2026`);
      await pg.page.waitForFunction(
        (title) => document.querySelector("[data-records-drawn] h2")?.textContent === title,
        b.title,
        { timeout: LIMIT_MS }
      );
      // Every row shown, as after Show More.
      const more = pg.page.locator("[data-records-drawn] button:visible", { hasText: "Show More" });
      if (await more.count()) await more.click();
      assert.deepEqual(await fits(), { page: true, board: true, width: 390 }, b.slug);
    }
  } finally {
    await pg.close();
  }
});
