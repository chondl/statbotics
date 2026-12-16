// The Records page in a real browser over the real export (R4.10, R4.11): each view draws
// from its one record file, and no board scrolls sideways on a 390 px phone. What this
// shows that no unit test can: the export's shell and rewrite serve /records/{board}, the
// page reads its file at the fixed address the reader gives it, and the laid-out page fits
// the phone's width.
//
// The fixture states hold the made-up record files of tests/fixtures/records/ at their
// fixed addresses (makeFixtures.mjs, RECORD_FILES).
import assert from "node:assert/strict";
import { test } from "node:test";

import { BOARDS } from "../../src/pagesContent/records/boards.ts";
import { PHONE, suite } from "./suite.mjs";

const S = await suite();
const LIMIT_MS = 15000;

// Opens an address and waits until the view's data is on screen (the page probe's content
// drawn, the page's content-drawn attribute) and the page has gone quiet. Returns the
// record files the data address was asked for meanwhile.
async function open(pg, path) {
  const mark = S.data.mark();
  await pg.load(path);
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

// Which file each view reads is tested once, without a browser (recordsReads.test.mjs);
// here one board address shows what only the export can: the shell and rewrite serve
// /records/{board} and the page reads its file at the fixed address.
test("a board address is served by its shell and draws from its one file", async () => {
  S.data.use("A");
  for (const [path, file, shows] of [["/records/biggest-upsets?year=2026", "records/2026/matches", "Showing 10 of 30."]]) {
    const pg = await S.open();
    try {
      assert.deepEqual(await open(pg, path), [file], path);
      assert.ok((await text(pg)).includes(shows), `${path}: ${shows}`);
    } finally {
      await pg.close();
    }
  }
});

// The table's layout at 1280 px, which only a browser shows: a streak's event count
// ("4 events") stays on one line. The class lists of the page (header included) carry no
// stray word "false" from a condition (the class builder is tested in classnames.test.mjs;
// this is the check that no page builds a class list another way).
test("Win streaks at 1280 px: the event count on one line, no class named false", async () => {
  S.data.use("A");
  const pg = await S.open({ context: { viewport: { width: 1280, height: 900 } } });
  try {
    await open(pg, "/records/win-streaks?year=2026");
    const seen = await pg.page.evaluate(() => {
      const cells = [...document.querySelectorAll("[data-records-drawn] table td")].filter((td) =>
        /^\d+ events?$/.test(td.textContent.trim())
      );
      const lines = cells.map((td) => {
        const range = document.createRange();
        range.selectNodeContents(td);
        return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
      });
      const falseClasses = [...document.querySelectorAll("[class]")].filter((el) =>
        el.getAttribute("class").split(/\s+/).includes("false")
      ).length;
      return { cells: cells.length, wrapped: lines.filter((n) => n > 1).length, falseClasses };
    });
    assert.ok(seen.cells > 0, "the board shows event counts");
    assert.deepEqual({ wrapped: seen.wrapped, falseClasses: seen.falseClasses }, { wrapped: 0, falseClasses: 0 });
  } finally {
    await pg.close();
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
