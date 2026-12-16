// The page collector's start condition (src/api/core/contentDrawn.ts): the page's content
// drawn, then the paint that follows it; or the bound, for a page whose content never draws.
import assert from "node:assert/strict";
import { test } from "node:test";

import { CONTENT_DRAWN_LIMIT_MS, makeContentDrawn } from "../src/api/core/contentDrawn.ts";

// A controlled clock: animation frames and timers run only when the test says.
function world() {
  let now = 0;
  let frames = [];
  const timers = [];
  const gate = makeContentDrawn({
    frame: (fn) => frames.push(fn),
    timer: (fn, ms) => timers.push({ at: now + ms, fn }),
  });
  return {
    gate,
    // Runs the frame callbacks due now; ones they ask for wait for the next frame.
    frame() {
      const due = frames;
      frames = [];
      for (const fn of due) fn();
    },
    advance(ms) {
      now += ms;
      for (const t of timers.filter((t) => t.at <= now)) {
        timers.splice(timers.indexOf(t), 1);
        t.fn();
      }
    },
  };
}

test("runs two frames after the content is drawn: after the paint that shows it", () => {
  const w = world();
  const ran = [];
  w.gate.whenDrawn(() => ran.push("collector"));
  w.frame();
  w.advance(CONTENT_DRAWN_LIMIT_MS - 1);
  assert.deepEqual(ran, [], "nothing before the content is drawn, however long the page waits");
  w.gate.mark();
  assert.deepEqual(ran, [], "not in the commit that put the content in the document");
  w.frame();
  assert.deepEqual(ran, [], "not in the frame that paints it");
  w.frame();
  assert.deepEqual(ran, ["collector"]);
  // Once: a later mark (a move inside the site) and the bound start nothing more.
  w.gate.mark();
  w.frame();
  w.frame();
  w.advance(CONTENT_DRAWN_LIMIT_MS);
  assert.deepEqual(ran, ["collector"]);
});

test("content drawn before the start is asked for: the start runs at once", () => {
  const w = world();
  const ran = [];
  w.gate.mark();
  w.frame();
  w.frame();
  w.gate.whenDrawn(() => ran.push("collector"));
  assert.deepEqual(ran, ["collector"]);
});

test("a page whose content never draws starts at the bound, counted from the start's request", () => {
  const w = world();
  const ran = [];
  w.advance(5000);
  w.gate.whenDrawn(() => ran.push("collector"));
  w.advance(CONTENT_DRAWN_LIMIT_MS - 1);
  assert.deepEqual(ran, []);
  w.advance(1);
  assert.deepEqual(ran, ["collector"]);
  // The mark after the bound starts nothing more.
  w.gate.mark();
  w.frame();
  w.frame();
  assert.deepEqual(ran, ["collector"]);
});

test("a mark whose frames are pending when the bound passes still starts once", () => {
  const w = world();
  const ran = [];
  w.gate.whenDrawn(() => ran.push("collector"));
  w.gate.mark();
  w.frame();
  w.advance(CONTENT_DRAWN_LIMIT_MS);
  w.frame();
  assert.deepEqual(ran, ["collector"]);
});

test("two starts asked for (the page collector and the idle set) each run once, after the paint", () => {
  const w = world();
  const ran = [];
  w.gate.whenDrawn(() => ran.push("collector"));
  w.gate.whenDrawn(() => ran.push("idle set"));
  w.gate.mark();
  w.frame();
  assert.deepEqual(ran, []);
  w.frame();
  assert.deepEqual(ran, ["collector", "idle set"]);
  w.advance(CONTENT_DRAWN_LIMIT_MS);
  assert.deepEqual(ran, ["collector", "idle set"]);
});
