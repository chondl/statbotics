// No numbers change after a page appears. The page probe records every distinct text of
// the main column from navigation until the page is quiet; between two loads the fake data
// address moves from version A of every file to version B, which differs in one marker
// value. Only a real browser over the real export shows what is drawn, and when.
import assert from "node:assert/strict";
import { test } from "node:test";

import { MARK, ROOKIES, T0 } from "./makeFixtures.mjs";
import { suite } from "./suite.mjs";

const S = await suite();

// The text that shows version v on each page.
const shown = {
  home: (v) => ROOKIES[v].toLocaleString("en-US"),
  other: (v) => MARK[v],
};
// The current-season team page also lists 2027bbb, a settled event: its stored copy is
// drawn by design (the fresh-or-settled rule), so only the team's own name, from its
// fresh files (season part and team/{n}), shows the version there.
const markerOf = (path) => {
  if (path === "/") return shown.home;
  if (path === "/team/254") return (v) => `Cheesy Poofs ${MARK[v]}`;
  return shown.other;
};

async function texts(pg) {
  return (await pg.probe()).texts.map((t) => t.text);
}

const FRESH = [
  ["home", "/"],
  ["teams", "/teams"],
  ["team-254", "/team/254"],
  ["event-2027aaa", "/event/2027aaa"],
];

test("a fresh page whose file changed draws the new version once and never the stored one", async () => {
  for (const [id, path] of FRESH) {
    const mark = markerOf(path);
    S.data.use("A");
    const pg = await S.open();
    try {
      await pg.load(path, { clock: T0 });
      assert.ok(
        (await texts(pg)).at(-1).includes(mark("A")),
        `${id}: version A drawn on the cold load`
      );
      S.data.use("B");
      await pg.load(path, { clock: T0 + 61_000, how: "reload" });
      const all = await texts(pg);
      assert.ok(
        !all.some((t) => t.includes(mark("A"))),
        `${id}: the stored version A was drawn after the minute`
      );
      assert.ok(
        all.at(-1).includes(mark("B")),
        `${id}: version B is not on screen after the minute`
      );
      const flips = all.filter(
        (t, i) => i > 0 && t.includes(mark("B")) !== all[i - 1].includes(mark("B"))
      );
      assert.equal(flips.length, 1, `${id}: version B appeared and went away again`);
    } finally {
      await pg.close();
    }
  }
});

const SETTLED = [
  ["event-2027bbb", "/event/2027bbb"],
  ["event-2024casj", "/event/2024casj"],
  ["teams-2024", "/teams?year=2024"],
  ["team-254-2024", "/team/254/2024"],
];

test("a settled page whose file changed keeps the stored version on screen and shows the new one on the next load", async () => {
  for (const [id, path] of SETTLED) {
    S.data.use("A");
    const pg = await S.open();
    try {
      await pg.load(path, { clock: T0 });
      S.data.use("B");
      await pg.load(path, { clock: T0 + 61_000, how: "reload" });
      const second = await texts(pg);
      assert.ok(second.at(-1).includes(MARK.A), `${id}: the stored version A is not on screen`);
      assert.ok(
        !second.some((t) => t.includes(MARK.B)),
        `${id}: version B was drawn on the load that found version A stored`
      );
      await pg.load(path, { clock: T0 + 62_000, how: "reload" });
      const third = await texts(pg);
      assert.ok(!third.some((t) => t.includes(MARK.A)), `${id}: version A drawn on the next load`);
      assert.ok(
        third.at(-1).includes(MARK.B),
        `${id}: version B is not on screen on the next load`
      );
    } finally {
      await pg.close();
    }
  }
});

test("the Teams table does not change after content drawn", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/teams", { clock: T0 });
    const { tableAtDrawn } = await pg.probe();
    const now = await pg.page.evaluate(
      () =>
        document.querySelector("#__next .min-h-screen > :nth-child(2) tbody")?.textContent ?? null
    );
    assert.ok(tableAtDrawn, "no table at content drawn");
    assert.equal(now, tableAtDrawn, "the table's text changed after content drawn");
  } finally {
    await pg.close();
  }
});
