// The static export and its hosting settings (contract 4.3 and amendment A4).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";

import { SHELLS } from "../scripts/postexport.mjs";
import { headersFor } from "./cloudflareHeaders.mjs";
import { oneWordTarget } from "../src/pagesContent/shared/notFoundTarget.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const require = createRequire(import.meta.url);

function redirectRules() {
  return read("public/_redirects")
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith("#"))
    .map((l) => l.split(/\s+/));
}

test("/apikey sends the browser to the API page, permanently", () => {
  assert.deepEqual(redirectRules()[0], ["/apikey", "/docs/api", "301"]);
});

test("each dynamic page kind is rewritten to its shell copy, longest pattern first", () => {
  assert.deepEqual(redirectRules().slice(1), [
    ["/team/:team/:year", "/_shell/team-year", "200"],
    ["/team/:team", "/_shell/team", "200"],
    ["/event/:event_id", "/_shell/event", "200"],
    ["/match/:match_id", "/_shell/match", "200"],
    ["/records/:board", "/_shell/records-board", "200"],
  ]);
});

test("every rewrite target is a shell the post-export step writes, with no brackets", () => {
  const written = SHELLS.map(([, to]) => "/" + to.replace(/\.html$/, ""));
  const targets = redirectRules()
    .filter((r) => r[2] === "200")
    .map((r) => r[1]);
  assert.deepEqual([...targets].sort(), [...written].sort());
  for (const t of targets) assert.doesNotMatch(t, /[[\]]/);
});

test("the shells copy the dynamic pages next build exports", () => {
  assert.deepEqual(SHELLS, [
    ["event/[event_id].html", "_shell/event.html"],
    ["match/[match_id].html", "_shell/match.html"],
    ["team/[team].html", "_shell/team.html"],
    ["team/[team]/[year].html", "_shell/team-year.html"],
    ["records/[board].html", "_shell/records-board.html"],
  ]);
});

test("next.config.js builds a static export with nothing a static host cannot serve", () => {
  const config = require("../next.config.js");
  assert.equal(config.output, "export");
  assert.deepEqual(config.images, { unoptimized: true });
  for (const key of ["redirects", "rewrites", "headers"]) assert.equal(config[key], undefined, key);
});

test("the export script builds in production mode and writes the shells", () => {
  const pkg = JSON.parse(read("package.json"));
  assert.equal(pkg.scripts.export, "NODE_ENV=production next build && node scripts/postexport.mjs");
});

test("HTML is kept 4 hours and /_next/static/* a year", () => {
  const text = read("public/_headers");
  for (const page of ["/teams", "/team/254", "/"]) {
    assert.equal(headersFor(text, page)["cache-control"], "public, max-age=14400", page);
  }
  assert.equal(
    headersFor(text, "/_next/static/chunks/x.js")["cache-control"],
    "public, max-age=31536000, immutable",
  );
});

test("the 404 page sends on only a one-word address shaped like a team, event or match", () => {
  assert.equal(oneWordTarget(["254"]), "/team/254");
  assert.equal(oneWordTarget(["2026cancmp"]), "/event/2026cancmp");
  assert.equal(oneWordTarget(["2026CANCMP"]), "/event/2026cancmp");
  assert.equal(oneWordTarget(["2026cancmp_qm1"]), "/match/2026cancmp_qm1");
  assert.equal(oneWordTarget(["2026cancmp_sf4m1"]), "/match/2026cancmp_sf4m1");
  // A mistyped address stays on "Page not found".
  assert.equal(oneWordTarget(["foo"]), null);
  assert.equal(oneWordTarget(["tems"]), null);
  assert.equal(oneWordTarget(["123456"]), null);
  assert.equal(oneWordTarget(["foo_bar"]), null);
  assert.equal(oneWordTarget(["2026cancmp_x"]), null);
  assert.equal(oneWordTarget(["nope", "deeper"]), null);
  assert.equal(oneWordTarget([]), null);
});

test("the site is an assets-only Worker: no code, no routes", () => {
  const toml = read("wrangler.toml");
  assert.match(toml, /^\[assets\]$/m);
  assert.match(toml, /^directory = "\.\/out"$/m);
  assert.match(toml, /^html_handling = "auto-trailing-slash"$/m);
  assert.match(toml, /^not_found_handling = "404-page"$/m);
  assert.doesNotMatch(toml, /^main\s*=/m);
  assert.doesNotMatch(toml, /routes?\]|^route/m);
});
