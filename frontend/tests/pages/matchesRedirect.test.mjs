// R4.8 in a real browser over the real export: the Noteworthy tab's old address opens the
// Records page, and Back does not return to the old address. The mapping itself is tested
// in ../recordsRedirect.test.mjs; this shows what only the page can: that the exported
// Matches page reads its own hash, moves to the Records page, and replaces the history
// entry rather than adding one.
import assert from "node:assert/strict";
import { test } from "node:test";

import { T0 } from "./makeFixtures.mjs";
import { suite } from "./suite.mjs";

const S = await suite();

test("the Noteworthy tab's address opens Highest scores, and Back does not return to it", async () => {
  S.data.use("A");
  const pg = await S.open();
  try {
    await pg.load("/", { clock: T0 });
    await pg.load("/matches?year=2026#noteworthy");
    const at = new URL(pg.page.url());
    assert.equal(at.pathname + at.search + at.hash, "/records/highest-scores?year=2026");
    assert.match(await pg.page.innerText("[data-records-drawn]"), /Highest scores/i);
    await pg.page.goBack({ waitUntil: "commit" });
    await pg.page.waitForFunction(() => location.pathname !== "/records/highest-scores");
    assert.equal(new URL(pg.page.url()).pathname, "/", "Back returned to the old address");
  } finally {
    await pg.close();
  }
});
