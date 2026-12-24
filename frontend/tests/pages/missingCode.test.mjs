// A part of a page whose code is not served (a lazily loaded tab's script, a simulation
// worker's script) shows the status line in its place and is reported once, instead of
// "Loading data, please wait..." for ever with nothing sent. What no unit test can show:
// webpack's chunk loading and Next's dynamic import failing in a real browser, and a real
// worker's error event when its script answers 404.
import assert from "node:assert/strict";
import { test } from "node:test";

import { readFileSync, readdirSync } from "node:fs";

import { T0 } from "./makeFixtures.mjs";
import { OUT_DIR, suite } from "./suite.mjs";

const S = await suite();
const LIMIT_MS = 20000;
const PART_NOT_LOADED = "Could not load this part of the page. Reload the page to load it again.";

const tab = (page, title) => page.locator("button[data-tab]", { hasText: title }).first();
const notFound = (route) =>
  route.fulfill({ status: 404, contentType: "text/html", body: "<html></html>" });

// The chunk ids of the export's worker scripts: webpack names each in its starter as
// `new Worker(….u(<id>)…`. A worker's request reaches the route as a plain script request
// with no `sec-fetch-dest`, so it is told by its file name.
function workerChunkIds() {
  const dir = `${OUT_DIR}/_next/static/chunks`;
  const ids = new Set();
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".js"))) {
    for (const m of readFileSync(`${dir}/${f}`, "utf8").matchAll(/new Worker\([^)]*?\.u\((\d+)\)/g)) ids.add(m[1]);
  }
  assert.ok(ids.size > 0, "the export names no worker script");
  return [...ids];
}

test("a lazily loaded tab whose script is not served shows the status line and reports the error", async () => {
  S.data.use("A");
  const pg = await S.open();
  let report = null;
  try {
    await pg.load("/event/2027aaa", { clock: T0 });
    // From here on no script of the site is served, as for a tab whose build is gone.
    await pg.context.route(/\/_next\/static\/chunks\//, notFound);
    report = S.sentry.received((e) => e.tags?.kind === "caught-error", LIMIT_MS, S.sentry.mark());
    await tab(pg.page, "Simulation").click();
    await pg.page.getByText(PART_NOT_LOADED).waitFor({ timeout: LIMIT_MS });
    assert.equal(await pg.page.getByText("Loading data, please wait").count(), 0);
    const { event } = await report;
    assert.equal(event.exception?.values?.[0]?.type, "ChunkLoadError");
  } finally {
    await report?.catch(() => {});
    await pg.close();
  }
});

// The chunk of the intent reads' readers (api/intentPageReads.ts): the one lazily loaded
// chunk (webpack names those `<id>.<hash>.js`) that builds the season figures file's path.
function intentReadersChunk() {
  const dir = `${OUT_DIR}/_next/static/chunks`;
  const found = readdirSync(dir).filter((n) => /^\d+\.[0-9a-f]+\.js$/.test(n) && readFileSync(`${dir}/${n}`, "utf8").includes("season_figures/"));
  assert.equal(found.length, 1, `the readers' chunk: ${found.join(", ")}`);
  return found[0];
}

// An intent read toward a team, event or match page needs its readers' chunk
// (api/intentPageReads.ts), which every page loads once its content is drawn and the browser
// is idle (intentReads.ts). A chunk not served is a fault of the intent reads, caught there
// and reported as a caught error, like a tab's missing code; the visitor's click then reads
// as without an intent read.
test("the intent reads' readers whose code is not served report the error", async () => {
  S.data.use("A");
  const pg = await S.open();
  let report = null;
  try {
    const chunk = intentReadersChunk();
    await pg.context.route((url) => url.pathname.endsWith(`/_next/static/chunks/${chunk}`), notFound);
    report = S.sentry.received((e) => e.tags?.kind === "caught-error", LIMIT_MS, S.sentry.mark());
    await pg.load("/teams", { clock: T0 });
    const { event } = await report;
    assert.equal(event.exception?.values?.[0]?.type, "ChunkLoadError");
  } finally {
    await report?.catch(() => {});
    await pg.close();
  }
});

test("a simulation worker whose script is not served shows the status line and reports it", async () => {
  S.data.use("A");
  const pg = await S.open();
  let report = null;
  try {
    await pg.load("/event/2027aaa", { clock: T0 });
    const workers = new RegExp(`/_next/static/chunks/(${workerChunkIds().join("|")})\\.`);
    await pg.context.route(workers, notFound);
    report = S.sentry.received((e) => e.tags?.kind === "caught-error", LIMIT_MS, S.sentry.mark());
    await tab(pg.page, "Simulation").click();
    await pg.page.getByText(PART_NOT_LOADED).waitFor({ timeout: LIMIT_MS });
    const { event } = await report;
    assert.match(event.exception?.values?.[0]?.value ?? "", /^Simulation worker failed: /);
  } finally {
    await report?.catch(() => {});
    await pg.close();
  }
});
