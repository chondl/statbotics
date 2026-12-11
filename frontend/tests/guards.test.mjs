// Guards that keep pages off the mirror's server (contract 4.2): pages read only
// prepared files, and exactly two reads (filtered Noteworthy, filtered Upcoming
// Matches) go to the server, from one module.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const FRONTEND = fileURLToPath(new URL("..", import.meta.url));
const SRC = join(FRONTEND, "src");

function sourceFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...sourceFiles(p));
    else if (/\.(ts|tsx|js|jsx)$/.test(name)) out.push(p);
  }
  return out;
}

const files = sourceFiles(SRC).map((p) => ({
  rel: relative(SRC, p).split("\\").join("/"),
  text: readFileSync(p, "utf8"),
}));

test("BACKEND_URL is used only by the server exceptions and the API pages", () => {
  const allowed = ["constants.tsx", "api/serverExceptions.ts", "pages/docs/api.tsx", "pages/docs/rest.tsx"];
  const users = files.filter((f) => /\bBACKEND_URL\b/.test(f.text)).map((f) => f.rel);
  assert.ok(users.includes("api/serverExceptions.ts"));
  assert.deepEqual(
    users.filter((u) => !allowed.includes(u)),
    [],
    "only the two server exceptions and the API pages may name the mirror's server"
  );
});

test("the server exceptions are exactly two", () => {
  const text = files.find((f) => f.rel === "api/serverExceptions.ts").text;
  const exports = text.match(/^\s*export\b.*$/gm) ?? [];
  assert.equal(exports.length, 2, exports.join("\n"));
  assert.match(text, /export async function getFilteredNoteworthyMatches\(/);
  assert.match(text, /export async function getFilteredUpcomingMatches\(/);
});

test("fetch( appears only in the data layer, the TBA photo helper and the simulation worker", () => {
  const allowed = (rel) =>
    rel.startsWith("api/") || rel === "utils.tsx" || rel === "pagesContent/event/[event_id]/worker.ts";
  const users = files.filter((f) => /\bfetch\(/.test(f.text)).map((f) => f.rel);
  assert.deepEqual(users.filter((u) => !allowed(u)), []);
});

test("nothing outside the data layer reaches the bucket or the server by address", () => {
  const offenders = files
    .filter((f) => !f.rel.startsWith("api/") && f.rel !== "constants.tsx")
    .filter((f) => f.rel !== "pages/docs/rest.tsx") // the API reference shows the server's own docs
    .filter((f) => /\bBUCKET_URL\b|storage\.googleapis\.com|\/v3\/site/.test(f.text))
    .map((f) => f.rel);
  assert.deepEqual(offenders, []);
});

test("the storage module has no query() and no fallback flag", () => {
  const text = files.find((f) => f.rel === "api/storage.tsx").text;
  assert.doesNotMatch(text, /\bquery\b|checkBucket|BACKEND_URL/);
});

test("the API page reads no data", () => {
  const text = files.find((f) => f.rel === "pages/docs/api.tsx").text;
  assert.doesNotMatch(text, /\bfetch\(|from "\.\.\/\.\.\/api\//);
  assert.ok(!files.some((f) => f.rel === "pages/apikey.tsx"), "/apikey is a redirect, not a page");
});
