// Intent reads in the real export: a link the visitor is about to follow starts its page's
// first reads. These show what the unit tests (tests/intentReads.test.mjs) cannot: that
// the document's listeners see the real links Next renders, that the browser's pointer,
// touch and click events reach them, and that the page then opened by the click finds its
// data in the read function's memo and sends no request of its own.
//
// Time: the page clock is paused while the pointer moves, so a dwell timer fires only when
// the test moves the clock (runFor); no test waits out the dwell in real time.
import assert from "node:assert/strict";
import { test } from "node:test";

import { INTENT_DWELL_MS } from "../../src/api/core/intent.ts";
import { CASJ_TEAM, T0 } from "./makeFixtures.mjs";
import { listed, suite } from "./suite.mjs";

const S = await suite();
const k = (path, state = "A") => S.fx.keyOf(state, path);
const LIMIT_MS = 5000;

const linkTo = (pg, href) => pg.page.locator(`a[href="${href}"]`).first();

// Pauses the page clock (timers stop; events, requests and rendering go on).
async function pause(pg) {
  const now = await pg.page.evaluate(() => Date.now());
  await pg.context.clock.pauseAt(now + 1);
}

// The data requests made while `act` runs with the page clock paused, then moved by
// `moveMs`, then running again until the data address is quiet.
async function whilePaused(pg, act, moveMs = 0) {
  const mark = S.data.mark();
  await pause(pg);
  await act();
  if (moveMs) await pg.context.clock.runFor(moveMs);
  await pg.context.clock.resume();
  await pg.waitQuiet();
  return listed(S.data.since(mark).map((e) => ({ ...e, path: e.path.replace(/\.bin$/, "") })));
}

// Moves the pointer onto a link in one step (no sweep over others on the way). The box is
// taken before the clock pauses: actionability checks wait on animation frames.
async function pointAt(pg, href) {
  const link = linkTo(pg, href);
  await link.scrollIntoViewIfNeeded();
  const b = await link.boundingBox();
  return () => pg.page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
}

async function hover(pg, href) {
  return whilePaused(pg, await pointAt(pg, href), INTENT_DWELL_MS);
}

// The request-count table's intent cases: from a page, the pointer rests on a link for the
// dwell, then clicks it. The destination's first reads go at the hover; the click sends
// no data request before content drawn, and none after it.
const ROWS = [
  {
    id: "past-season team page",
    from: "/event/2024casj",
    link: `/team/${CASJ_TEAM}/2024`,
    intent: [k(`team/${CASJ_TEAM}/2024`)],
  },
  {
    id: "event page",
    from: `/team/${CASJ_TEAM}/2024`,
    link: "/event/2024casj",
    intent: [k("event/2024casj")],
  },
  {
    // The second stage too: the season part's row names the team's events, and their
    // files are read once it arrives (2027aaa is the page shown, held and current).
    id: "current-season team page",
    from: "/event/2027aaa",
    link: "/team/254/2027",
    intent: ["live/team_years/2027.part=0", S.fx.partKeyOf("A", 0), k("team/254"), k("event/2027bbb")],
  },
];

for (const row of ROWS) {
  test(`intent requests: hover for the dwell then click, ${row.id}: the request starts at the hover, none at the click`, async () => {
    S.data.use("A");
    const pg = await S.open();
    try {
      await pg.load(row.from, { clock: T0 });
      assert.deepEqual(await hover(pg, row.link), [...row.intent].sort(), `${row.id}: at the hover`);
      const moved = await pg.click(linkTo(pg, row.link), row.link);
      assert.deepEqual(listed(moved.before), [], `${row.id}: at the click, before content drawn`);
      // After content drawn, the pointer still rests where it clicked, now perhaps on a
      // link of the new page, whose own intent read may start: only the destination's
      // files must not be asked again.
      const again = listed(moved.after).filter((p) => row.intent.includes(p.replace(/ 404$/, "")));
      assert.deepEqual(again, [], `${row.id}: at the click, after content drawn`);
    } finally {
      await pg.close();
    }
  });
}

test("a sweep across links starts no request", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const links = pg.page.locator('tbody a[href^="/team/"]');
    await links.first().scrollIntoViewIfNeeded();
    const boxes = [];
    for (let i = 0; i < 6; i++) boxes.push(await links.nth(i).boundingBox());
    assert.ok(boxes.every((b) => b && b.height > 0), "six visible team links");
    // A point beside the first link that is on no link: where the sweep ends.
    const rest = { x: boxes[0].x - 40, y: boxes[0].y + boxes[0].height / 2 };
    const onLink = await pg.page.evaluate(
      ({ x, y }) => !!document.elementFromPoint(x, y)?.closest("a"),
      rest
    );
    assert.equal(onLink, false, "the resting point is off every link");
    const requests = await whilePaused(
      pg,
      async () => {
        for (const b of boxes) await pg.page.mouse.move(b.x + b.width / 2, b.y + b.height / 2, { steps: 3 });
        await pg.page.mouse.move(rest.x, rest.y, { steps: 3 });
      },
      10 * INTENT_DWELL_MS
    );
    assert.deepEqual(requests, []);
  } finally {
    await pg.close();
  }
});

test("touch down starts the intent read", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const key = `${k(`team/${CASJ_TEAM}/2024`)}.bin`;
    const requests = await whilePaused(pg, async () => {
      // With the clock paused no dwell can fire: the press alone starts the read.
      const arrived = S.data.received((p) => p === key, LIMIT_MS);
      await linkTo(pg, `/team/${CASJ_TEAM}/2024`).dispatchEvent("pointerdown", {
        pointerType: "touch",
        isPrimary: true,
        bubbles: true,
      });
      await arrived;
    });
    assert.deepEqual(requests, [k(`team/${CASJ_TEAM}/2024`)]);
  } finally {
    await pg.close();
  }
});

test("save-data starts no request", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.context.addInitScript(() =>
      Object.defineProperty(Navigator.prototype, "connection", {
        configurable: true,
        get: () => ({ saveData: true, effectiveType: "4g" }),
      })
    );
    await pg.load("/event/2024casj", { clock: T0 });
    const href = `/team/${CASJ_TEAM}/2024`;
    const link = linkTo(pg, href);
    const point = await pointAt(pg, href);
    const requests = await whilePaused(
      pg,
      async () => {
        await point();
        await link.dispatchEvent("pointerdown", { pointerType: "touch", bubbles: true });
        await link.evaluate((a) => a.focus());
      },
      10 * INTENT_DWELL_MS
    );
    assert.deepEqual(requests, [], "no intent read");
    // The page's own read is untouched.
    const moved = await pg.click(link, href);
    assert.deepEqual(listed(moved.before), [k(`team/${CASJ_TEAM}/2024`)]);
  } finally {
    await pg.close();
  }
});

test("a failed intent read still leaves a working page", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const href = `/team/${CASJ_TEAM}/2024`;
    const key = k(`team/${CASJ_TEAM}/2024`);
    S.data.fail(`${key}.bin`);
    const intent = await hover(pg, href);
    assert.deepEqual(intent, [key], "the intent read was made");
    assert.equal(S.data.log.findLast((e) => e.path === `${key}.bin`).status, 503);
    // The page's own read asks again, and the page draws its data.
    const moved = await pg.click(linkTo(pg, href), href);
    assert.deepEqual(listed(moved.before), [key]);
    const texts = (await pg.probe()).texts.map((x) => x.text);
    assert.ok(!texts.some((x) => x.includes("Could not load")), "the status line was shown");
  } finally {
    await pg.close();
  }
});
