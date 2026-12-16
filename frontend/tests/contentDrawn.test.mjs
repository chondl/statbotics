// The page collector's start condition (src/api/core/contentDrawn.ts): the page's content
// drawn, then the paint that follows it; or the bound, for a page whose content never draws.
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import ts from "typescript";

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

test("two starts asked for (the page collector and the idle set) each run once, after the paint, each told drawn", () => {
  const w = world();
  const ran = [];
  w.gate.whenDrawn((start) => ran.push(["collector", start]));
  w.gate.whenDrawn((start) => ran.push(["idle set", start]));
  w.gate.mark();
  w.frame();
  assert.deepEqual(ran, []);
  w.frame();
  assert.deepEqual(ran, [["collector", "drawn"], ["idle set", "drawn"]]);
  w.advance(CONTENT_DRAWN_LIMIT_MS);
  assert.deepEqual(ran, [["collector", "drawn"], ["idle set", "drawn"]]);
});

test("each start has its own bound, counted from its own request; the bound tells only that start", () => {
  const w = world();
  const ran = [];
  w.gate.whenDrawn((start) => ran.push(["collector", start]));
  w.advance(4000);
  w.gate.whenDrawn((start) => ran.push(["idle set", start]));
  w.advance(CONTENT_DRAWN_LIMIT_MS - 4000);
  assert.deepEqual(ran, [["collector", "bound"]]);
  w.gate.mark();
  w.frame();
  w.frame();
  assert.deepEqual(ran, [["collector", "bound"], ["idle set", "drawn"]]);
  w.advance(CONTENT_DRAWN_LIMIT_MS);
  assert.deepEqual(ran, [["collector", "bound"], ["idle set", "drawn"]]);
});

// --- The static check: each page's content path renders <ContentDrawn /> -------------------
//
// A page's content path is followed through what it renders: from a file to the file a JSX
// element's tag was imported from (a value import, by a relative path, or a dynamic
// `import()` bound to the tag's name), never through an import alone, a type import or a
// comment. A file counts when it renders the element `<ContentDrawn />` in JSX. The status
// line, `components/DataStatus.tsx`, does not count: it renders the element only on its
// "could not load" branch, so a page that reaches it alone marks itself drawn when its data
// is missing and never when its content is shown. The check is file-level (a file that
// renders the element in one component counts for all its components) and cannot tell
// whether every branch of a page renders it; the page suite visits every page route of the
// fixture and asserts the collector started by `drawn` (requests.test.mjs).
export const STATUS_LINE_ONLY = new Set(["components/DataStatus.tsx"]);

function resolveModule(from, spec, isFile) {
  const base = join(dirname(from), spec);
  for (const candidate of [base, `${base}.tsx`, `${base}.ts`, join(base, "index.tsx"), join(base, "index.ts")]) {
    if (isFile(candidate)) return candidate;
  }
  return null;
}

// What one file renders: whether it renders <ContentDrawn /> in JSX, and the files whose
// imported components it renders.
export function renders(file, text, isFile) {
  const sf = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const bound = new Map();
  let drawn = false;
  const rendered = new Set();
  const relative = (spec) => (spec.startsWith(".") ? resolveModule(file, spec, isFile) : null);
  // First every binding of a component to a file, then every JSX tag (an import may follow
  // its first use).
  const bind = (node) => {
    if (ts.isImportDeclaration(node) && node.importClause && !node.importClause.isTypeOnly) {
      const target = relative(node.moduleSpecifier.text);
      const c = node.importClause;
      if (target && c.name) bound.set(c.name.text, target);
      if (target && c.namedBindings && ts.isNamedImports(c.namedBindings)) {
        for (const el of c.namedBindings.elements) if (!el.isTypeOnly) bound.set(el.name.text, target);
      }
    }
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.initializer) {
      const find = (n) => {
        if (ts.isCallExpression(n) && n.expression.kind === ts.SyntaxKind.ImportKeyword) {
          const arg = n.arguments[0];
          const target = arg && ts.isStringLiteral(arg) ? relative(arg.text) : null;
          if (target) bound.set(node.name.text, target);
        }
        ts.forEachChild(n, find);
      };
      find(node.initializer);
    }
    ts.forEachChild(node, bind);
  };
  const tags = (node) => {
    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      const tag = node.tagName.getText(sf);
      if (tag === "ContentDrawn") drawn = true;
      else if (bound.has(tag)) rendered.add(bound.get(tag));
    }
    ts.forEachChild(node, tags);
  };
  bind(sf);
  tags(sf);
  return { drawn, rendered: [...rendered] };
}

// Whether a page's content path reaches a file that renders <ContentDrawn /> (but the status
// line). `root`: the folder STATUS_LINE_ONLY's paths are relative to.
export function reachesContentDrawn(page, root, readText, isFile) {
  const seen = new Set();
  const todo = [page];
  while (todo.length) {
    const file = todo.pop();
    if (seen.has(file)) continue;
    seen.add(file);
    const r = renders(file, readText(file), isFile);
    if (r.drawn && !STATUS_LINE_ONLY.has(relative(root, file))) return true;
    todo.push(...r.rendered);
  }
  return false;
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

const realFile = (p) => existsSync(p) && statSync(p).isFile();
const realText = (p) => readFileSync(p, "utf8");

test("every page route's content path renders <ContentDrawn />, so a new page cannot leave the collector to the bound", () => {
  const pages = pageFiles(join(SRC, "pages"));
  assert.ok(pages.length >= 15, `${pages.length} pages`);
  const forgot = pages.filter((p) => !reachesContentDrawn(p, SRC, realText, realFile)).map((p) => relative(SRC, p));
  assert.deepEqual(forgot, []);
});

// The check on pages it must fail (re-review finding 4), in a folder of its own.
function virtual(files) {
  const root = "/v/src";
  const map = new Map(Object.entries(files).map(([k, v]) => [join(root, k), v]));
  return {
    reaches: (page) => reachesContentDrawn(join(root, page), root, (p) => map.get(p), (p) => map.has(p)),
  };
}

const DATA_STATUS = `import ContentDrawn from "./ContentDrawn";
export default function DataStatus({ missing }) { return missing ? <div><ContentDrawn /></div> : null; }`;
const CONTENT_DRAWN = "export default function ContentDrawn() { return null; }";

test("a page whose content reaches only the status line fails the check", () => {
  const v = virtual({
    "components/DataStatus.tsx": DATA_STATUS,
    "components/ContentDrawn.tsx": CONTENT_DRAWN,
    "pages/compare.tsx": `import DataStatus from "../components/DataStatus";
const Page = () => <div><DataStatus missing={false} /><table /></div>;
export default Page;`,
  });
  assert.equal(v.reaches("pages/compare.tsx"), false);
});

test("an import that is never rendered, a type import or a comment does not satisfy the check", () => {
  const files = {
    "components/ContentDrawn.tsx": CONTENT_DRAWN,
    "components/Shown.tsx": `import ContentDrawn from "./ContentDrawn";
export default function Shown() { return <div><ContentDrawn /></div>; }`,
    "pages/imported.tsx": `import Shown from "../components/Shown";
export default function Page() { return <div />; }`,
    "pages/typed.tsx": `import type Shown from "../components/Shown";
export default function Page() { return <div />; }`,
    "pages/commented.tsx": `// renders <ContentDrawn /> somewhere, says this comment
export default function Page() { return <div />; }`,
    "pages/real.tsx": `import Shown from "../components/Shown";
export default function Page() { return <Shown />; }`,
    "pages/lazy.tsx": `import dynamic from "next/dynamic";
const Shown = dynamic(() => import("../components/Shown"));
export default function Page() { return <Shown />; }`,
  };
  const v = virtual(files);
  assert.equal(v.reaches("pages/imported.tsx"), false);
  assert.equal(v.reaches("pages/typed.tsx"), false);
  assert.equal(v.reaches("pages/commented.tsx"), false);
  assert.equal(v.reaches("pages/real.tsx"), true);
  assert.equal(v.reaches("pages/lazy.tsx"), true);
});
