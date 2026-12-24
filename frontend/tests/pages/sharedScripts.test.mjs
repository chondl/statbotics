// The scripts every page loads (the shared scripts: those every page's HTML names) stay the
// size they were before the season figures file's readers, so a page that reads none of the
// new files loads and runs no more script than before (measured: 5 KB more in _app made the
// Events, Records and home pages 10 to 25 ms slower on a phone). What no unit test can show:
// which modules the bundler puts in the shared scripts. It reads the export, no browser.
//
// When a change adds shared code on purpose, this test fails and names each script's size
// against the recorded one; the change then records the new figures in sharedScripts.json
// (and the build they are from) in the same commit, so the growth is a decision a reviewer
// sees, never a drift.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { OUT_DIR } from "./suite.mjs";

const RECORDED = JSON.parse(readFileSync(new URL("./sharedScripts.json", import.meta.url), "utf8"));

// The bytes the shared scripts may grow by with no new figures: 1,195 are the season-file
// build's own (measured on its export: the store's hooks for the companion reads, 851; intent
// reads loading the event pages' reads, 265; a companion's weight in the intent reads'
// bound, 40; an export name the team figures reads use, 36; webpack's chunk map, 24; less
// 21 in pageReads.ts), and the rest is room for a lazily loaded chunk a change adds, whose
// name and hash cost a few bytes in webpack's runtime and the build manifest.
const ALLOWANCE_BYTES = 1280;

// A script's name without its content hash or build id (`pages/_app`, `webpack`, `_buildManifest`).
const nameOf = (src) =>
  src
    .replace(/^\/_next\/static\/(chunks\/)?/, "")
    .replace(/^[^/]+\/(_buildManifest|_ssgManifest)\.js$/, "$1")
    .replace(/-[0-9a-f]{16}\.js$/, "")
    .replace(/\.js$/, "");

function sharedScripts() {
  const pages = [];
  const walk = (dir) => {
    for (const name of readdirSync(dir)) {
      const p = join(dir, name);
      if (statSync(p).isDirectory()) {
        if (name !== "_next") walk(p);
      } else if (name.endsWith(".html")) pages.push(p);
    }
  };
  walk(OUT_DIR);
  let shared = null;
  for (const page of pages) {
    const named = new Set(
      [...readFileSync(page, "utf8").matchAll(/src="(\/_next\/static\/[^"]+\.js)"/g)].map((m) => m[1])
    );
    shared = shared ? new Set([...shared].filter((s) => named.has(s))) : named;
  }
  assert.ok(pages.length > 10 && shared.size > 0, `the export at ${OUT_DIR} names no shared script`);
  return [...shared].map((src) => ({ name: nameOf(src), text: readFileSync(join(OUT_DIR, src)) }));
}

test("the shared scripts are no larger than the recorded build's, within the allowance", () => {
  const scripts = sharedScripts();
  const rows = scripts.map((s) => ({ name: s.name, bytes: s.text.length, recorded: RECORDED.bytes[s.name] }));
  const unrecorded = rows.filter((r) => r.recorded === undefined).map((r) => r.name);
  assert.deepEqual(unrecorded, [], "a shared script sharedScripts.json does not record");
  const total = rows.reduce((n, r) => n + r.bytes, 0);
  const recorded = Object.values(RECORDED.bytes).reduce((n, b) => n + b, 0);
  const table = rows.map((r) => `  ${r.name}: ${r.bytes} (recorded ${r.recorded}, ${r.bytes - r.recorded >= 0 ? "+" : ""}${r.bytes - r.recorded})`);
  assert.ok(
    total <= recorded + ALLOWANCE_BYTES,
    `the shared scripts are ${total} bytes, ${total - recorded} more than build ${RECORDED.build.slice(0, 8)}'s ${recorded} (allowance ${ALLOWANCE_BYTES}):\n${table.join("\n")}`
  );
});

test("no shared script names a family of the season-file design beyond the path grammar", () => {
  const scripts = sharedScripts();
  for (const [family, recorded] of Object.entries(RECORDED.families)) {
    const where = scripts
      .map((s) => ({ name: s.name, count: s.text.toString("utf8").split(family).length - 1 }))
      .filter((w) => w.count > 0);
    const count = where.reduce((n, w) => n + w.count, 0);
    assert.ok(
      count <= recorded,
      `${family} appears ${count} times in the shared scripts (${where.map((w) => `${w.name} ${w.count}`).join(", ")}), build ${RECORDED.build.slice(0, 8)} ${recorded}`
    );
  }
});
