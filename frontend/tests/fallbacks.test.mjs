// The frontend fallback guard (requirements G1; interfaces 8).
//
// It flags, by syntax tree (TypeScript's own parser), every site in the frontend that could
// carry on when something expected is absent or failing:
//
// - a `catch` block with no `throw` in it, and a `.catch(` handler that is not an inline
//   function with a `throw` (kind `handler`), in `frontend/src`;
// - `?? []`, `|| []`, `?? {}`, `|| {}` and a ternary with `[]` or `{}` as a branch (kind
//   `default`), in `frontend/src/api`;
// - `process.env.X` read with a default (`??`, `||`, or as a ternary's condition) (kind `env`),
//   in `frontend/src`, `frontend/scripts` and the frontend's own config files, outside
//   `frontend/next.config.js`.
//
// Every flagged site is on the allowed-fallbacks list (`backend/tests/data/allowed_fallbacks.json`)
// as `kept`, `baseline` or `unfixed` (M27's three sites; a site awaiting the owner's
// decision would be one too, named with its condition, and none is); this guard owns the entries whose file does not end in
// `.py`, and the Python guard (`backend/tests/test_allowed_fallbacks.py`) the rest, including
// the round end states. What no syntax rule here can see (a plain `if (!x) return`,
// `.then(ok, () => [])`, `Promise.allSettled`, a catching wrapper whose callers use its
// `undefined`, anything assembled at run time) is left to the declared list's `for_each` (G2)
// and the review lens (G5).
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import ts from "typescript";

const REPO = fileURLToPath(new URL("../..", import.meta.url));
const LIST_PATH = join(REPO, "backend/tests/data/allowed_fallbacks.json");

// The guard's scope, as globs from the repository's root (pinned in the root CLAUDE.md by
// backend/tests/test_documents.py).
// `api-worker/src/**` is the API Worker (the server-on-Cloudflare build), under every
// kind from its first line; its settings arrive as `env.X` (or `this.env.X`), not
// `process.env`.
export const SCOPE = {
  handler: ["frontend/src/**", "api-worker/src/**"],
  default: ["frontend/src/api/**", "api-worker/src/**"],
  env: ["frontend/src/**", "frontend/scripts/**", "frontend/*.js", "api-worker/src/**"],
};
const WORKER = "api-worker/";
const ENV_EXEMPT = "frontend/next.config.js";

// Each status's count among this guard's entries. The coordinator sets these at each merge
// from the units' reported counts; a unit never edits them.
const PINNED = { kept: 41, baseline: 5, unfixed: 3 };

const SOURCE = /\.(ts|tsx|js|jsx|mjs|cjs)$/;

function walkFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...walkFiles(p));
    else if (SOURCE.test(name)) out.push(p);
  }
  return out;
}

function globFiles(pattern) {
  const rel = (p) => relative(REPO, p).split("\\").join("/");
  if (pattern.endsWith("/**")) {
    const dir = join(REPO, pattern.slice(0, -3));
    return existsSync(dir) ? walkFiles(dir).map(rel) : [];
  }
  const slash = pattern.lastIndexOf("/");
  const dir = join(REPO, pattern.slice(0, slash));
  const ext = pattern.slice(slash + 2); // "*.js" -> ".js"
  return readdirSync(dir)
    .filter((n) => n.endsWith(ext) && statSync(join(dir, n)).isFile())
    .map((n) => rel(join(dir, n)));
}

const collapse = (line) => line.trim().split(/\s+/).join(" ");

function isEmptyValue(node) {
  while (node && ts.isParenthesizedExpression(node)) node = node.expression;
  return (
    !!node &&
    ((ts.isArrayLiteralExpression(node) && node.elements.length === 0) ||
      (ts.isObjectLiteralExpression(node) && node.properties.length === 0))
  );
}

function isProcessEnv(node) {
  while (node && ts.isParenthesizedExpression(node)) node = node.expression;
  if (!node || !(ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node))) return false;
  const target = node.expression;
  return (
    ts.isPropertyAccessExpression(target) &&
    target.name.text === "env" &&
    ts.isIdentifier(target.expression) &&
    target.expression.text === "process"
  );
}

// A Worker's setting: `env.X`, `env["X"]`, `this.env.X`.
function isWorkerEnv(node) {
  while (node && ts.isParenthesizedExpression(node)) node = node.expression;
  if (!node || !(ts.isPropertyAccessExpression(node) || ts.isElementAccessExpression(node))) return false;
  const target = node.expression;
  if (ts.isIdentifier(target)) return target.text === "env";
  return (
    ts.isPropertyAccessExpression(target) &&
    target.name.text === "env" &&
    target.expression.kind === ts.SyntaxKind.ThisKeyword
  );
}

function hasThrow(node) {
  let found = false;
  const visit = (n) => {
    if (found) return;
    if (ts.isThrowStatement(n)) found = true;
    else ts.forEachChild(n, visit);
  };
  visit(node);
  return found;
}

function nameOf(node) {
  if (ts.isFunctionDeclaration(node) || ts.isMethodDeclaration(node) || ts.isClassDeclaration(node)) {
    return node.name ? node.name.getText() : null;
  }
  if (ts.isGetAccessor(node) || ts.isSetAccessor(node)) return node.name.getText();
  if (ts.isArrowFunction(node) || ts.isFunctionExpression(node) || ts.isClassExpression(node)) {
    const p = node.parent;
    if (ts.isVariableDeclaration(p) || ts.isPropertyAssignment(p) || ts.isPropertyDeclaration(p)) {
      return p.name.getText();
    }
  }
  return null;
}

function functionOf(node) {
  const parts = [];
  for (let n = node.parent; n; n = n.parent) {
    const name = nameOf(n);
    if (name) parts.unshift(name);
  }
  return parts.length ? parts.join(".") : "<module>";
}

// Every flagged site of one file, as list entries without a status. `kinds` says which
// kinds this file is in scope for.
export function scanSource(rel, text, kinds) {
  const kindOfScript = rel.endsWith(".tsx") || rel.endsWith(".jsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
  const sf = ts.createSourceFile(rel, text, ts.ScriptTarget.Latest, true, kindOfScript);
  const lines = text.split("\n");
  const sites = [];
  const isEnv = rel.startsWith(WORKER) ? (n) => isProcessEnv(n) || isWorkerEnv(n) : isProcessEnv;
  const add = (node, at, kind) => {
    const line = sf.getLineAndCharacterOfPosition(at).line;
    sites.push({ file: rel, function: functionOf(node), snippet: collapse(lines[line]), kind });
  };
  const visit = (node) => {
    if (kinds.has("handler")) {
      if (ts.isCatchClause(node) && !hasThrow(node.block)) add(node, node.getStart(sf), "handler");
      if (
        ts.isCallExpression(node) &&
        ts.isPropertyAccessExpression(node.expression) &&
        node.expression.name.text === "catch"
      ) {
        const handler = node.arguments[0];
        const inlineThrows =
          handler && (ts.isArrowFunction(handler) || ts.isFunctionExpression(handler)) && hasThrow(handler.body);
        if (!inlineThrows) add(node, node.expression.name.getStart(sf), "handler");
      }
    }
    if (ts.isBinaryExpression(node)) {
      const op = node.operatorToken.kind;
      const defaulting = op === ts.SyntaxKind.QuestionQuestionToken || op === ts.SyntaxKind.BarBarToken;
      if (defaulting && kinds.has("default") && isEmptyValue(node.right)) {
        add(node, node.operatorToken.getStart(sf), "default");
      }
      if (defaulting && kinds.has("env") && isEnv(node.left)) add(node, node.left.getStart(sf), "env");
    }
    if (ts.isConditionalExpression(node)) {
      if (kinds.has("default")) {
        for (const branch of [node.whenTrue, node.whenFalse]) {
          if (isEmptyValue(branch)) add(node, branch.getStart(sf), "default");
        }
      }
      if (kinds.has("env") && isEnv(node.condition)) add(node, node.condition.getStart(sf), "env");
    }
    ts.forEachChild(node, visit);
  };
  visit(sf);
  return sites;
}

export function scopeKinds() {
  const byFile = new Map();
  for (const [kind, patterns] of Object.entries(SCOPE)) {
    for (const pattern of patterns) {
      for (const rel of globFiles(pattern)) {
        if (kind === "env" && rel === ENV_EXEMPT) continue;
        if (!byFile.has(rel)) byFile.set(rel, new Set());
        byFile.get(rel).add(kind);
      }
    }
  }
  return byFile;
}

function scanRepo() {
  const sites = [];
  for (const [rel, kinds] of scopeKinds()) sites.push(...scanSource(rel, readFileSync(join(REPO, rel), "utf8"), kinds));
  return sites;
}

const LIST = JSON.parse(readFileSync(LIST_PATH, "utf8"));
const own = (entries) => entries.filter((e) => !e.file.endsWith(".py"));
const key = (e) => JSON.stringify([e.file, e.function, e.snippet, e.kind]);

function minus(a, b) {
  const left = new Map();
  for (const k of b.map(key)) left.set(k, (left.get(k) ?? 0) + 1);
  const out = [];
  for (const k of a.map(key)) {
    if (left.get(k) > 0) left.set(k, left.get(k) - 1);
    else out.push(k);
  }
  return out.sort();
}

function headingSlugs(markdown) {
  const slugs = new Set();
  for (const line of markdown.split("\n")) {
    const m = /^#{1,6}\s+(.*)$/.exec(line);
    if (m) slugs.add(m[1].trim().toLowerCase().replace(/[^\w\- ]/g, "").replace(/ /g, "-"));
  }
  return slugs;
}

function referenceProblems(e) {
  const problems = [];
  if ("test" in e) {
    const [path, name] = e.test.split("::");
    const file = join(REPO, path);
    if (!name || !existsSync(file)) problems.push(`no test file ${path}`);
    else {
      const text = readFileSync(file, "utf8");
      const found = path.endsWith(".py")
        ? new RegExp(`^\\s*(async\\s+)?def ${name}\\(`, "m").test(text)
        : ['"', "'", "`"].some((q) => text.includes(`${q}${name}${q}`));
      if (!found) problems.push(`no test "${name}" in ${path}`);
    }
  }
  if ("decided_in" in e) {
    const [path, anchor] = e.decided_in.split("#");
    const file = join(REPO, path);
    if (!anchor || !existsSync(file)) problems.push(`no document ${path}`);
    else if (!headingSlugs(readFileSync(file, "utf8")).has(anchor)) problems.push(`no section #${anchor} in ${path}`);
  }
  return problems;
}

const SITES = scanRepo();

test("no unlisted fallback", () => {
  assert.deepEqual(minus(SITES, own(LIST.entries)), []);
});

test("no stale entry", () => {
  assert.deepEqual(minus(own(LIST.entries), SITES), []);
});

test("each kept entry's test and deciding section exist", () => {
  const problems = own(LIST.entries)
    .filter((e) => e.status === "kept" || e.status === "unfixed")
    .flatMap((e) => referenceProblems(e).map((p) => `${key(e)}: ${p}`));
  assert.deepEqual(problems, []);
});

test("counts equal their pins", () => {
  const counts = { kept: 0, baseline: 0, unfixed: 0 };
  for (const e of own(LIST.entries)) counts[e.status] += 1;
  assert.deepEqual(counts, PINNED);
});

test("every scope glob names a file", () => {
  const empty = Object.values(SCOPE).flat().filter((p) => globFiles(p).length === 0);
  assert.deepEqual(empty, []);
});

// Sample tests: the guard fails on a real unlisted fallback of each kind.
const flags = (rel, text, kinds) => minus(scanSource(rel, text, new Set(kinds)), own(LIST.entries)).map((k) => JSON.parse(k));

test("sample: a catch that carries on is flagged; one that throws is not", () => {
  const text = [
    "export async function readTeams(read) {",
    "  try {",
    "    return await read('teams/all');",
    "  } catch (e) {",
    "    return [];",
    "  }",
    "}",
  ].join("\n");
  assert.deepEqual(flags("frontend/src/api/new.ts", text, ["handler"]), [
    ["frontend/src/api/new.ts", "readTeams", "} catch (e) {", "handler"],
  ]);
  const bare = "const load = () => { try { go(); } catch { /* nothing */ } };";
  assert.deepEqual(flags("frontend/src/components/x.tsx", bare, ["handler"]), [
    ["frontend/src/components/x.tsx", "load", bare, "handler"],
  ]);
  const rethrows = "function f() { try { go(); } catch (e) { report(e); throw e; } }";
  assert.deepEqual(flags("frontend/src/api/new.ts", rethrows, ["handler"]), []);
});

test("sample: a .catch( handler is flagged unless it throws inline", () => {
  for (const text of ["p.catch(() => null);", "p.catch(fault);", "p.then(ok).catch(function () { return []; });"]) {
    assert.equal(flags("frontend/src/api/new.ts", text, ["handler"]).length, 1, text);
  }
  assert.deepEqual(flags("frontend/src/api/new.ts", "p.catch((e) => { throw new Error(String(e)); });", ["handler"]), []);
});

test("sample: an empty-value default in the data layer is flagged", () => {
  const cases = [
    "const teams = data?.teams ?? [];",
    "const teams = data.teams || [];",
    "const byKey = data.byKey ?? {};",
    "const byKey = data.byKey || ({});",
    "const teams = ok ? data.teams : [];",
    "const byKey = !ok ? {} : data.byKey;",
  ];
  for (const text of cases) {
    assert.deepEqual(flags("frontend/src/api/new.ts", `export const f = (data, ok) => { ${text} };`, ["default"]).map((s) => s[3]), ["default"], text);
  }
  // A non-empty default, or a type, is not an empty value.
  assert.deepEqual(flags("frontend/src/api/new.ts", "const n = data.n ?? 0; let t: {} = x; const a = x ?? [1];", ["default"]), []);
});

test("sample: an environment read with a default is flagged", () => {
  for (const text of [
    'export const BUCKET_URL = process.env.BUCKET_URL ?? "https://example.com";',
    'export const A = process.env.A || "x";',
    'export const B = process.env["B"] ? process.env["B"] : "y";',
  ]) {
    assert.deepEqual(flags("frontend/src/constants.tsx", text, ["env"]).map((s) => s[3]), ["env"], text);
  }
  assert.deepEqual(flags("frontend/src/constants.tsx", "export const C = process.env.C;", ["env"]), []);
  // next.config.js is the one file allowed to default a setting (it refuses instead).
  assert.ok(!scopeKinds().has(ENV_EXEMPT));
});

test("sample: the API Worker's setting read with a default, a carrying catch and an empty default are flagged", () => {
  const rel = "api-worker/src/new.ts";
  for (const text of [
    'export const f = (env) => env.ROW_STORE_TOKEN ?? "";',
    'export const g = (env) => env["PUBLISH_PROBE"] || "1";',
    "export class A { h() { return this.env.LIMITS_ACT ? this.env.LIMITS_ACT : '0'; } }",
  ]) {
    assert.deepEqual(flags(rel, text, ["env"]).map((s) => s[3]), ["env"], text);
  }
  assert.deepEqual(flags(rel, "export const t = (env) => env.ROW_STORE_TOKEN;", ["env"]), []);
  // `env` read with a default outside the Worker is not this rule's: the frontend has no `env` binding.
  assert.deepEqual(flags("frontend/src/api/new.ts", 'const x = env.A ?? "";', ["env"]), []);
  assert.deepEqual(flags(rel, "async function r(s) { try { return await s.read(); } catch { return null; } }", ["handler"]).map((s) => s[3]), ["handler"]);
  assert.deepEqual(flags(rel, "export const rows = (a) => a.rows ?? [];", ["default"]).map((s) => s[3]), ["default"]);
  // The Worker's source is in every kind's scope.
  for (const [rel2, kinds] of scopeKinds()) {
    if (rel2.startsWith("api-worker/src/")) assert.deepEqual([...kinds].sort(), ["default", "env", "handler"]);
  }
});
