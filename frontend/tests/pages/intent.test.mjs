// Intent reads in the real export: a link the visitor is about to follow starts its page's
// first reads. These show what the unit tests (tests/intentReads.test.mjs) cannot: that
// the document's listeners see the real links Next renders, that the browser's pointer,
// touch, wheel, keyboard and click events reach them as the design says (scrolling and
// quick tabbing start nothing), and that the page then opened by the click finds its data
// in the read function's memo and sends no request of its own.
//
// Time: the page clock is paused while the pointer, touch or keyboard acts, so a dwell
// timer fires only when the test moves the clock (runFor); no test waits out a dwell in
// real time. Scrolling needs the browser to scroll and send its events, which takes a few
// short real waits.
import assert from "node:assert/strict";
import { test } from "node:test";

import { INTENT_DWELL_MS, INTENT_FOCUS_DWELL_MS } from "../../src/api/core/intent.ts";
import { CASJ_TEAM, T0 } from "./makeFixtures.mjs";
import { PHONE, listed, suite } from "./suite.mjs";

const S = await suite();
const k = (path, state = "A") => S.fx.keyOf(state, path);
// A failure bound only: a passing test never waits it out, and a loaded machine must not
// fail on it.
const LIMIT_MS = 20000;
const LONG = 10 * INTENT_FOCUS_DWELL_MS;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const CASJ_HREF = `/team/${CASJ_TEAM}/2024`;
const CASJ_KEY = k(`team/${CASJ_TEAM}/2024`);

const linkTo = (pg, href) => pg.page.locator(`a[href="${href}"]`).first();
const stripped = (entries) => entries.map((e) => ({ ...e, path: e.path.replace(/\.bin$/, "") }));

// The page clock, paused and moved by the test (timers stop; events, requests and
// rendering go on). The page's time runs until the pause takes hold, so a time read before
// pausing may already lie in the past by then (pauseAt refuses it). The time is frozen
// first at the reading, so the pause consumes nothing; each move is counted, and the
// resume restarts time from the reading plus the moves.
function pageClock(pg) {
  let at = 0;
  let moved = 0;
  return {
    async pause() {
      at = await pg.page.evaluate(() => Date.now());
      moved = 0;
      await pg.context.clock.setFixedTime(at);
      await pg.context.clock.pauseAt(at);
    },
    async runFor(ms) {
      moved += ms;
      await pg.context.clock.runFor(ms);
    },
    async resume() {
      await pg.context.clock.setSystemTime(at + moved);
      await pg.context.clock.resume();
    },
  };
}

// The data requests made while `act(clock)` runs with the page clock paused, then moved by
// `moveMs`, then running again until the data address is quiet.
async function whilePaused(pg, act, moveMs = 0) {
  const mark = S.data.mark();
  const clock = pageClock(pg);
  await clock.pause();
  await act(clock);
  if (moveMs) await clock.runFor(moveMs);
  await clock.resume();
  await pg.waitQuiet();
  return listed(stripped(S.data.since(mark)));
}

// Scrolls a link into view and resolves once the browser has sent that scroll's event, so
// the event comes before anything the test does next, whatever the machine's load. (The
// page's animation frames are the fake clock's, not the browser's: waiting on them does
// not order anything against the browser's own events.)
async function scrollIntoView(link) {
  await link.evaluate(
    (a) =>
      new Promise((resolve) => {
        const before = a.getBoundingClientRect().top;
        a.scrollIntoView({ block: "nearest" });
        if (a.getBoundingClientRect().top === before) resolve();
        else document.addEventListener("scroll", () => resolve(), { once: true, capture: true });
      })
  );
}

// Scrolls the page by dy and resolves once the browser has sent the scroll's event.
async function scrollBy(pg, dy) {
  await pg.page.evaluate(
    (d) =>
      new Promise((resolve) => {
        document.addEventListener("scroll", () => resolve(), { once: true, capture: true });
        window.scrollBy(0, d);
      }),
    dy
  );
}

// Waits until the browser shows the element as hovered: its update of what lies under a
// pointer at rest has reached the page. Polled from here, not by the page's (fake) timers.
async function untilHovered(el) {
  const end = Date.now() + LIMIT_MS;
  while (!(await el.evaluate((e) => e.matches(":hover")))) {
    if (Date.now() > end) throw new Error("the element never came under the pointer");
    await sleep(10);
  }
}

// Moves the pointer onto a link in one step (no sweep over others on the way). The box is
// taken before the clock pauses: actionability checks wait on animation frames.
async function pointAt(pg, link) {
  await scrollIntoView(link);
  const b = await link.boundingBox();
  return () => pg.page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
}

async function hover(pg, href) {
  return whilePaused(pg, await pointAt(pg, linkTo(pg, href)), INTENT_DWELL_MS);
}

// A link added to the page at a fixed place, with the given attributes.
async function inject(pg, attrs) {
  await pg.page.evaluate((a) => {
    document.getElementById("__intent_test")?.remove();
    const el = document.createElement("a");
    el.id = "__intent_test";
    for (const [name, value] of Object.entries(a)) el.setAttribute(name, value);
    el.textContent = "link";
    el.style.cssText =
      "position:fixed;left:600px;top:420px;width:200px;height:40px;z-index:99999;display:block;background:#fff";
    document.body.append(el);
  }, attrs);
  return pg.page.locator("#__intent_test");
}

async function openQualMatches(pg) {
  await pg.page.getByText("Qual Matches", { exact: true }).first().click();
  await pg.page.waitForFunction(() => document.querySelectorAll('a[href^="/team/"]').length > 100);
  await pg.waitQuiet();
}

// Moves the pointer away from every link, to a place no page puts one.
const restAway = (pg) => pg.page.mouse.move(1278, 450);

// The request-count table's intent cases: from a page, the pointer rests on a link for the
// dwell, then clicks it. The destination's first reads go at the hover; the click sends
// no data request, before content drawn or after it (the new page drawn under the pointer
// at rest starts none).
const ROWS = [
  {
    id: "past-season team page",
    from: "/event/2024casj",
    link: CASJ_HREF,
    intent: [CASJ_KEY],
  },
  {
    id: "event page",
    from: CASJ_HREF,
    link: "/event/2024casj",
    // The event file and its season figures file.
    intent: [k("event/2024casj"), k("season_figures/2024")],
  },
  {
    // The second stage too: the season part's row names the team's events, and their
    // files are read once it arrives (2027aaa is the page shown, held and current), the
    // season figures file with them, at the read event's address.
    id: "current-season team page",
    from: "/event/2027aaa",
    link: "/team/254/2027",
    intent: [
      "live/team_years/2027.part=0",
      S.fx.partKeyOf("A", 0),
      k("team/254"),
      k("event/2027bbb"),
      k("season_figures/2027"),
    ],
    // Once the page has its data: its team figures part (the Summary view's), not a first
    // read of the page.
    click: [k("team_figures/2027.part=0")],
  },
];

for (const row of ROWS) {
  test(`intent requests: hover for the dwell then click, ${row.id}: the request starts at the hover, no first read at the click`, async () => {
    S.data.use("A");
    const pg = await S.open();
    try {
      await pg.load(row.from, { clock: T0 });
      assert.deepEqual(await hover(pg, row.link), [...row.intent].sort(), `${row.id}: at the hover`);
      const moved = await pg.click(linkTo(pg, row.link), row.link);
      assert.deepEqual(
        listed([...moved.before, ...moved.after]),
        [...(row.click ?? [])].sort(),
        `${row.id}: at the click`
      );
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
    await scrollIntoView(links.first());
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
      LONG
    );
    assert.deepEqual(requests, []);
  } finally {
    await pg.close();
  }
});

test("a wheel scroll with the pointer at rest over links starts no request", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    await openQualMatches(pg);
    const link = pg.page.locator('a[href^="/team/"]').filter({ visible: true }).nth(8);
    await (await pointAt(pg, link))();
    // The pointer rests on a link: that is intent, and its read may go.
    await sleep(2 * INTENT_DWELL_MS);
    await pg.waitQuiet();
    const before = await link.evaluate((a) => a.getAttribute("href"));
    const under = [];
    // The clock runs here: the browser tells the page what came under the pointer only
    // as its own time passes. Each step waits a few dwells, in which a dwell would fire.
    const mark = S.data.mark();
    for (let i = 0; i < 6; i++) {
      await pg.page.mouse.wheel(0, 120);
      await sleep(4 * INTENT_DWELL_MS);
      under.push(
        await pg.page.evaluate(() => document.querySelector("a:hover")?.getAttribute("href") ?? null)
      );
    }
    await pg.waitQuiet();
    const requests = listed(stripped(S.data.since(mark)));
    assert.ok(
      under.some((h) => h && h !== before),
      `other links came under the pointer: ${under.join(" ")}`
    );
    assert.deepEqual(requests, []);
  } finally {
    await pg.close();
  }
});

// A scroll the visitor did not cause (the browser keeping content in place as the page
// grows, a page that scrolls itself) can come just after the pointer comes to rest on a
// link. It leaves the same link under the pointer, so the dwell goes on.
test("a scroll that leaves the same link under a resting pointer does not end its dwell", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const link = linkTo(pg, CASJ_HREF);
    const point = await pointAt(pg, link);
    const requests = await whilePaused(
      pg,
      async () => {
        await point();
        // The pointer has arrived; then the page scrolls by 2 px under it.
        await scrollBy(pg, 2);
        assert.ok(await link.evaluate((a) => a.matches(":hover")), "the link is still under the pointer");
      },
      INTENT_DWELL_MS
    );
    assert.deepEqual(requests, [CASJ_KEY]);
  } finally {
    await pg.close();
  }
});

// A link that a scroll brings under a pointer at rest is not intent; once the pointer moves
// on it, it is, though the pointer never crosses the link's edge again.
test("a link scrolled under a resting pointer starts its read once the pointer moves on it", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    // A plain area that scrolls with the page, with an in-site link 400 px down in it.
    const top = await pg.page.evaluate(() => window.scrollY + 100);
    await pg.page.evaluate(
      ({ y, href }) => {
        const area = document.createElement("div");
        area.style.cssText = `position:absolute;left:560px;top:${y}px;width:300px;height:800px;z-index:99999;background:#fff`;
        const a = document.createElement("a");
        a.id = "__intent_test";
        a.setAttribute("href", href);
        a.textContent = "link";
        a.style.cssText = "position:absolute;left:40px;top:520px;width:200px;height:40px;display:block";
        area.append(a);
        document.body.append(area);
      },
      { y: top, href: CASJ_HREF }
    );
    const link = pg.page.locator("#__intent_test");
    const arrived = await whilePaused(
      pg,
      async () => {
        await pg.page.mouse.move(700, 240);
        await scrollBy(pg, 400);
        await untilHovered(link);
      },
      LONG
    );
    assert.deepEqual(arrived, [], "a link that arrived under the pointer by a scroll");
    const nudged = await whilePaused(pg, () => pg.page.mouse.move(702, 242), INTENT_DWELL_MS);
    assert.deepEqual(nudged, [CASJ_KEY], "the pointer moved on the link");
  } finally {
    await pg.close();
  }
});

test("a touch scroll over a list of links starts no request", async () => {
  S.data.use("A");
  const pg = await S.open({ context: PHONE });
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    await openQualMatches(pg);
    await pg.page.evaluate(() => window.scrollTo(0, 500));
    const cdp = await pg.context.newCDPSession(pg.page);
    const linkAt = (x, y) =>
      pg.page.evaluate(({ x, y }) => !!document.elementFromPoint(x, y)?.closest('a[href^="/team/"]'), { x, y });
    let onLink = 0;
    const scrolledFrom = await pg.page.evaluate(() => window.scrollY);
    const requests = await whilePaused(
      pg,
      async () => {
        for (let g = 0; g < 6; g++) {
          const x = 120 + (g % 3) * 60;
          const y0 = 600;
          if (await linkAt(x, y0)) onLink += 1;
          await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y: y0 }] });
          for (let i = 1; i <= 8; i++) {
            await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y: y0 - i * 25 }] });
            await sleep(16);
          }
          await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
          await sleep(100);
        }
      },
      LONG
    );
    assert.ok(onLink >= 3, `gestures that began on a link: ${onLink}`);
    assert.ok((await pg.page.evaluate(() => window.scrollY)) > scrolledFrom, "the list scrolled");
    assert.equal(new URL(pg.page.url()).pathname, "/event/2024casj");
    assert.deepEqual(requests, []);
  } finally {
    await pg.close();
  }
});

test("a tap on a link starts the intent read at its release", async () => {
  S.data.use("A");
  const pg = await S.open({ context: PHONE });
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    await openQualMatches(pg);
    // The tap's click is stopped, so only the intent read can ask for the file.
    await pg.page.evaluate(() =>
      document.addEventListener("click", (e) => e.preventDefault(), { capture: true })
    );
    const link = pg.page.locator(`a[href^="/team/${CASJ_TEAM}"]`).filter({ visible: true }).first();
    const href = await link.getAttribute("href");
    assert.equal(href, CASJ_HREF);
    await scrollIntoView(link);
    const b = await link.boundingBox();
    const cdp = await pg.context.newCDPSession(pg.page);
    const requests = await whilePaused(pg, async () => {
      // With the clock paused no dwell can fire: the release alone starts the read.
      const arrived = S.data.received((p) => p === `${CASJ_KEY}.bin`, LIMIT_MS);
      const point = { x: b.x + b.width / 2, y: b.y + b.height / 2 };
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [point] });
      await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
      await arrived;
    });
    assert.deepEqual(requests, [CASJ_KEY]);
  } finally {
    await pg.close();
  }
});

test("a touch held on a link for the dwell starts the intent read", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const link = linkTo(pg, CASJ_HREF);
    await scrollIntoView(link);
    const held = await whilePaused(
      pg,
      () => link.dispatchEvent("pointerdown", { pointerType: "touch", isPrimary: true, bubbles: true }),
      INTENT_DWELL_MS
    );
    assert.deepEqual(held, [CASJ_KEY]);
  } finally {
    await pg.close();
  }
});

test("keyboard focus resting on a link starts the intent read; tabbing quickly through links starts none", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const first = pg.page.locator('tbody a[href^="/team/"]').first();
    await scrollIntoView(first);
    await restAway(pg);
    const quick = await whilePaused(
      pg,
      async (clock) => {
        // Keyboard focus on the table's first team link, then Tab through the rest.
        await pg.page.keyboard.press("Tab");
        await first.evaluate((a) => a.focus());
        for (let i = 0; i < 8; i++) {
          await clock.runFor(INTENT_FOCUS_DWELL_MS / 2);
          await pg.page.keyboard.press("Tab");
        }
        await pg.page.evaluate(() => document.activeElement?.blur());
      },
      LONG
    );
    assert.deepEqual(quick, [], "tabbing quickly");
    const link = linkTo(pg, CASJ_HREF);
    await scrollIntoView(link);
    const rested = await whilePaused(
      pg,
      async () => {
        await pg.page.keyboard.press("Tab");
        await link.evaluate((a) => a.focus());
        assert.ok(await link.evaluate((a) => a.matches(":focus-visible")), "focus shown");
      },
      INTENT_FOCUS_DWELL_MS
    );
    assert.deepEqual(rested, [CASJ_KEY], "focus resting on the link");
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
    const link = linkTo(pg, CASJ_HREF);
    const point = await pointAt(pg, link);
    const requests = await whilePaused(
      pg,
      async () => {
        await point();
        await link.dispatchEvent("pointerdown", { pointerType: "touch", bubbles: true });
        await pg.page.keyboard.press("Tab");
        await link.evaluate((a) => a.focus());
      },
      LONG
    );
    assert.deepEqual(requests, [], "no intent read");
    // The page's own read is untouched.
    const moved = await pg.click(link, CASJ_HREF);
    assert.deepEqual(listed(moved.before), [CASJ_KEY]);
  } finally {
    await pg.close();
  }
});

test("links to another origin, opening elsewhere or downloading start no request", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    for (const attrs of [
      { href: `http://127.0.0.2:6248${CASJ_HREF}` },
      { href: CASJ_HREF, target: "_blank" },
      { href: CASJ_HREF, download: "" },
    ]) {
      const link = await inject(pg, attrs);
      await restAway(pg);
      const requests = await whilePaused(pg, await pointAt(pg, link), LONG);
      assert.deepEqual(requests, [], JSON.stringify(attrs));
    }
    // The same link, in the site and plain: its read goes.
    const link = await inject(pg, { href: CASJ_HREF });
    await restAway(pg);
    assert.deepEqual(await whilePaused(pg, await pointAt(pg, link), LONG), [CASJ_KEY]);
  } finally {
    await pg.close();
  }
});

test("a link to the page shown starts no request, also after its data's minute", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2027aaa", { clock: T0 });
    // The fresh event file is past its minute: a read of it would ask the network.
    await pg.setClock(await pg.later(61_000));
    for (const href of ["/match/2027aaa_qm1", "/event/2027aaa"]) {
      const link = await inject(pg, { href });
      await restAway(pg);
      assert.deepEqual(await whilePaused(pg, await pointAt(pg, link), LONG), [], href);
    }
  } finally {
    await pg.close();
  }
});

test("a click while its intent read is in flight does not inherit that read's failure", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    const key = `${CASJ_KEY}.bin`;
    // The intent read's request is answered 503, and only once the page has opened on it.
    const mark = S.data.mark();
    S.data.fail(key);
    const release = S.data.hold(key);
    const point = await pointAt(pg, linkTo(pg, CASJ_HREF));
    const sent = S.data.received((p) => p === key, LIMIT_MS);
    const clock = pageClock(pg);
    await clock.pause();
    await point();
    await clock.runFor(INTENT_DWELL_MS);
    await clock.resume();
    await sent;
    const moving = pg.click(linkTo(pg, CASJ_HREF), CASJ_HREF);
    await pg.page.waitForFunction((h) => location.pathname === h, CASJ_HREF, { timeout: LIMIT_MS });
    // The page's own read starts on the destination page and shares the request in flight.
    await sleep(300);
    release();
    const moved = await moving;
    const answers = S.data
      .since(mark)
      .filter((e) => e.path === key).map((e) => e.status);
    assert.deepEqual(answers, [503, 200], "the page read again after the shared read failed");
    assert.deepEqual(listed(moved.before), [CASJ_KEY]);
    const texts = (await pg.probe()).texts.map((x) => x.text);
    assert.ok(!texts.some((x) => x.includes("Could not load")), "the status line was not shown");
  } finally {
    await pg.close();
  }
});

test("a failed intent read still leaves a working page", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/event/2024casj", { clock: T0 });
    S.data.fail(`${CASJ_KEY}.bin`);
    const intent = await hover(pg, CASJ_HREF);
    assert.deepEqual(intent, [CASJ_KEY], "the intent read was made");
    assert.equal(S.data.log.findLast((e) => e.path === `${CASJ_KEY}.bin`).status, 503);
    // The page's own read asks again, and the page draws its data.
    const moved = await pg.click(linkTo(pg, CASJ_HREF), CASJ_HREF);
    assert.deepEqual(listed(moved.before), [CASJ_KEY]);
    const texts = (await pg.probe()).texts.map((x) => x.text);
    assert.ok(!texts.some((x) => x.includes("Could not load")), "the status line was not shown");
  } finally {
    await pg.close();
  }
});


