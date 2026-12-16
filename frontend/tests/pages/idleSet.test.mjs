// The idle set in the real export (design section 6). It shows what the unit tests
// (tests/idleSet.test.mjs) cannot: that the real page starts it only after its content is
// drawn, that the browser's own cache then holds the bytes the next page's read asks for,
// and that the second page of the visit (Home to Events) draws without asking for them
// again within their freshness.
import assert from "node:assert/strict";
import { test } from "node:test";

import { T0 } from "./makeFixtures.mjs";
import { listed, suite } from "./suite.mjs";

const S = await suite();
const k = (path, state = "A") => S.fx.keyOf(state, path);
const TOP = "team_years/2027.limit=100.metric=epa";

test("the idle set: its files once after the first page's content is drawn, and the second page then reads none of them", async () => {
  S.data.use("A");
  const pg = await S.open({ idleSet: true });
  try {
    // No request routing here: a routed page has no HTTP cache, which this test is about.
    // (The reader's place the idle set finds is the visit's one lookup, tests/home.test.mjs
    // and tests/idleSet.test.mjs.)
    const home = await pg.load("/", { clock: T0 });
    // Before content drawn: the page's own reads only.
    assert.deepEqual(listed(home.before), ["home/listing", "home/live"]);
    // After it, each file of the idle set once; the home files the page holds are not
    // asked again. The events file is read through the index, the top-100 file at its
    // live copy and the record holders file at its own address, as their pages read them.
    const idle = [`live/${TOP}`, "manifest", k("events/2027"), "records/2027/holders"].sort();
    assert.deepEqual(listed(home.after), idle);

    // Home to Events: the Events page draws with none of the idle set's files asked again.
    const events = await pg.inSite("/events");
    const again = listed([...events.before, ...events.after]).filter((p) => idle.includes(p));
    assert.deepEqual(again, [], "the Events page asked again for files the idle set loaded");

    // Once a visit: a reload of the tab starts none.
    const reload = await pg.load("/", { clock: await pg.later(1000), how: "reload" });
    assert.deepEqual(listed(reload.after).filter((p) => idle.includes(p) && p !== "manifest"), []);
  } finally {
    await pg.close();
  }
});
