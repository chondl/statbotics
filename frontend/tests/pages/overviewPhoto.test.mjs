// R1.4: nothing on the team page's Overview tab moves when the robot photo arrives. The test
// holds back the event files (so the page draws only once the test lets it) and the photo
// request to The Blue Alliance, then answers the photo request with an imgur address and
// that picture. Only a real browser over the real export lays the page out at each width;
// the layout choice itself is tested without one (tests/teamPhoto.test.mjs).
import assert from "node:assert/strict";
import { test } from "node:test";

import { T0 } from "./makeFixtures.mjs";
import { PHONE, suite } from "./suite.mjs";

const S = await suite();
const LIMIT_MS = 5000;

const MEDIA = /^https:\/\/www\.thebluealliance\.com\/api\/v3\/team\/frc254\/media\/\d{4}$/;
const PICTURE = "https://i.imgur.com/teamphoto.png";
// A 1 by 1 PNG: the box scales whatever arrives, so its size does not matter here.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
  "base64"
);
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "X-TBA-Auth-Key",
  "Access-Control-Allow-Methods": "GET",
};

// Where the rank boxes, the offseason lines (the fixtures have none for team 254, so the
// divider under them stands for their place too) and the first match row are drawn.
function positions(page) {
  return page.evaluate(() => {
    const matchLinks = () =>
      [...document.querySelectorAll('#__next a[href^="/match/"]')].filter(
        (a) => a.getBoundingClientRect().width > 0
      );
    const at = (el) => {
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return { top: r.top + window.scrollY, left: r.left, width: r.width, height: r.height };
    };
    return {
      ranks: at(document.querySelector('[data-overview="ranks"]')),
      offseason: at(document.querySelector('[data-overview="offseason"]')),
      divider: at(document.querySelector('[data-overview="divider"]')),
      // A match row carries the link to its match (the phone and wide lists are both drawn,
      // one of them hidden).
      firstMatch: at(matchLinks()[0]),
    };
  });
}

const visible = (page, selector) =>
  page.evaluate((s) => {
    const el = document.querySelector(s);
    return !!el && el.getBoundingClientRect().width > 0;
  }, selector);

const WIDTHS = [
  ["1024 px", { viewport: { width: 1024, height: 900 } }, true],
  ["1280 px", { viewport: { width: 1280, height: 900 } }, true],
  ["390 px", PHONE, false],
];

for (const [name, context, wide] of WIDTHS) {
  test(`team page at ${name}: nothing moves when the robot photo arrives`, async () => {
    S.data.use("A");
    const pg = await S.open({ context });
    let answerPhoto;
    const photoGate = new Promise((r) => (answerPhoto = r));
    let photoAsked;
    const photoRequested = new Promise((r) => (photoAsked = r));
    try {
      await pg.page.route(MEDIA, async (route) => {
        if (route.request().method() === "OPTIONS") {
          await route.fulfill({ status: 204, headers: CORS });
          return;
        }
        photoAsked();
        await photoGate;
        await route.fulfill({
          status: 200,
          headers: { ...CORS, "Content-Type": "application/json" },
          body: JSON.stringify([{ type: "imgur", preferred: true, direct_url: PICTURE }]),
        });
      });
      await pg.page.route(PICTURE, (route) =>
        route.fulfill({ status: 200, headers: { "Content-Type": "image/png" }, body: PNG })
      );

      // The event files of team 254's two events, at every address the page may read them.
      const releases = [];
      for (const key of ["event/2027aaa", "event/2027bbb"]) {
        releases.push(S.data.hold(`live/${key}.bin`), S.data.hold(`${S.fx.keyOf("A", key)}.bin`));
      }
      const eventAsked = S.data.received(
        (p) => /(^|\/)event\/2027(aaa|bbb)\.bin$/.test(p),
        LIMIT_MS
      );
      const loading = pg.load("/team/254", { clock: T0 });
      await eventAsked;
      for (const release of releases) release();
      await loading;
      await photoRequested;

      const before = await positions(pg.page);
      assert.ok(before.ranks && before.divider && before.firstMatch, `${name}: page not drawn`);
      assert.equal(await visible(pg.page, '[data-overview="photo-top"]'), wide, "the top box");
      if (wide) {
        const box = await pg.page.evaluate(() => {
          const r = document.querySelector('[data-overview="photo-top"]').getBoundingClientRect();
          return { top: r.top, left: r.left, width: r.width, height: r.height };
        });
        assert.deepEqual([box.width, box.height], [300, 250], "the box's size");
        assert.ok(before.ranks.left + before.ranks.width <= box.left, "the box is beside the text");
        assert.ok(box.top < before.divider.top, "the box is wrapped under the text");
      }

      answerPhoto();
      const shown = wide ? '[data-overview="photo-top"] img' : '[data-overview="photo-end"] img';
      await pg.page.waitForFunction(
        (s) => {
          const img = document.querySelector(s);
          return !!img && img.complete && img.naturalWidth > 0;
        },
        shown,
        { timeout: LIMIT_MS }
      );
      const after = await positions(pg.page);
      assert.deepEqual(after, before, `${name}: something moved when the photo arrived`);

      if (!wide) {
        const below = await pg.page.evaluate(() => {
          const rows = [...document.querySelectorAll('#__next a[href^="/match/"]')].filter(
            (a) => a.getBoundingClientRect().width > 0
          );
          const last = rows[rows.length - 1].getBoundingClientRect().bottom;
          return (
            document.querySelector('[data-overview="photo-end"]').getBoundingClientRect().top >=
            last
          );
        });
        assert.ok(below, "the photo is not after the last event's matches");
      }
    } finally {
      await pg.close();
    }
  });
}
