// The page collector's start condition (src/api/core/contentDrawn.ts): the page's content
// drawn, then the paint that follows it; or the bound, for a page whose content never draws.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { CONTENT_DRAWN_LIMIT_MS, makeContentDrawn } from "../src/api/core/contentDrawn.ts";

const SRC = fileURLToPath(new URL("../src", import.meta.url));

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

test("the start is told which ran it: the content drawn, or the bound", () => {
  // The page records it (data-collector-start, _app.tsx), where the page suite reads it.
  const drawn = world();
  const a = [];
  drawn.gate.whenDrawn((start) => a.push(start));
  drawn.gate.mark();
  drawn.frame();
  drawn.frame();
  assert.deepEqual(a, ["drawn"]);
  const early = world();
  const b = [];
  early.gate.mark();
  early.frame();
  early.frame();
  early.gate.whenDrawn((start) => b.push(start));
  assert.deepEqual(b, ["drawn"]);
  const never = world();
  const c = [];
  never.gate.whenDrawn((start) => c.push(start));
  never.advance(CONTENT_DRAWN_LIMIT_MS);
  assert.deepEqual(c, ["bound"]);
});

// The modules a source file imports by a relative path, resolved as the build resolves them.
function imports(file) {
  const out = [];
  for (const m of readFileSync(file, "utf8").matchAll(/^import\s[^;]*?from\s+"(\.[^"]+)"/gms)) {
    const base = join(dirname(file), m[1]);
    for (const candidate of [base, `${base}.tsx`, `${base}.ts`, join(base, "index.tsx"), join(base, "index.ts")]) {
      if (existsSync(candidate) && statSync(candidate).isFile()) {
        out.push(candidate);
        break;
      }
    }
  }
  return out;
}

function pageFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...pageFiles(p));
    else if (/\.tsx$/.test(name) && !/^_(app|document)\.tsx$/.test(name)) out.push(p);
  }
  return out;
}

test("every page route reaches a <ContentDrawn />, so a new page cannot leave the collector to the bound", () => {
  // A static check: each file under src/pages (but _app and _document) imports, directly or
  // through the modules it imports, a module that renders <ContentDrawn />. It cannot tell
  // whether every branch of a page renders it; the page suite checks the start on each kind
  // of page it covers (requests.test.mjs).
  const pages = pageFiles(join(SRC, "pages"));
  assert.ok(pages.length >= 15, `${pages.length} pages`);
  const forgot = [];
  for (const page of pages) {
    const seen = new Set();
    const todo = [page];
    let found = false;
    while (todo.length && !found) {
      const file = todo.pop();
      if (seen.has(file)) continue;
      seen.add(file);
      if (/<ContentDrawn\s*\/>/.test(readFileSync(file, "utf8"))) found = true;
      else todo.push(...imports(file));
    }
    if (!found) forgot.push(relative(SRC, page));
  }
  assert.deepEqual(forgot, []);
});
