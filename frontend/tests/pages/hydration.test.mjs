// A first visit's first client render matches the exported HTML: no React hydration error
// (minified #418 and #423 in the export) and no other page error or console error while
// the page draws. What no unit test can show: hydration compares the real export's HTML
// with the browser's first render, which depends on what Next's router knows at that
// moment (an address with no query string is "ready" at once on a page that is not
// dynamic, such as /records).
import assert from "node:assert/strict";
import { test } from "node:test";

import { T0 } from "./makeFixtures.mjs";
import { SITE_ORIGIN, suite } from "./suite.mjs";

const S = await suite();
const LIMIT_MS = 20000;

for (const path of ["/records", "/records/biggest-upsets", "/matches", "/events"]) {
  test(`a first visit to ${path} hydrates with no error`, async () => {
    S.data.use("A");
    const pg = await S.open();
    const errors = [];
    pg.page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
    pg.page.on("console", (m) => {
      // A file the fixture lacks (the Matches page's Upcoming file) is the browser's own
      // network line, not the page's: the page shows its status line for it.
      if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errors.push(`console: ${m.text()}`);
    });
    try {
      await pg.setClock(T0);
      // The page probe knows only the data pages, so the load is plain; the collector's
      // start, two frames after the page marks its content drawn, says the page has drawn.
      await pg.page.goto(`${SITE_ORIGIN}${path}`, { waitUntil: "load" });
      await pg.page.waitForFunction(() => document.documentElement.getAttribute("data-collector-start"), null, {
        timeout: LIMIT_MS,
      });
      assert.equal(await pg.page.evaluate(() => document.documentElement.getAttribute("data-collector-start")), "drawn");
      assert.deepEqual(errors, []);
    } finally {
      await pg.close();
    }
  });
}
