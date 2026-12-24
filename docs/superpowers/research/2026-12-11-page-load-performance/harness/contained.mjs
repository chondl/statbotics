// The contained page-load measurement of the season-file build
// (docs/superpowers/research/2026-12-23-season-file/page-load.md): the runner (run.js) pointed
// at the page suite's fake site and data address (frontend/tests/pages), the earlier build's
// pages over the `embedded` fixture files against the new build's over each named file state
// (FILE_STATES: `embedded`, as served until ship 3, and `left_out`, after it), every entry
// path of the design's table, `broadband` and `phone`, 7 runs a cell; then a table per file
// state of medians and interquartile ranges with each cell's verdict under the plan's pass
// rule and its paired runs (a consistent cost marked), the open case apart, and the
// compatibility pass. Both builds' scripts and pages are served compressed, as the real site
// serves them (siteOptions.mjs).
//
//   node contained.mjs [--earlier <commit>] [--new <commit> | --new-out <dir>] [--runs 7]
//                      [--profiles broadband,phone] [--cells id,id] [--states embedded,left_out]
//                      [--export-cpus 0,1] [--compat-only]
//
// --earlier defaults to the merge base of origin/cph-staging and HEAD (the build without the
// readers). Each commit's test export is built once into .git/page-load-exports/<sha>/out
// (PAGE_LOAD_CACHE moves it) and kept; --new-out takes an export already built for the fake
// data address (frontend/out after `yarn test:pages`). Without --new or --new-out only the
// earlier build is run (both fixture sets, and the compatibility pass).
//
// It is a measurement, not a test: it never fails by time. It exits non-zero only when it
// could not measure (an export failed, a port was taken). Timings mean something only on an
// otherwise idle processor; the table says so with the load average it started under.
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { loadavg } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const HERE = dirname(fileURLToPath(import.meta.url));
const REPO = join(HERE, "../../../../..");
const PAGES = join(REPO, "frontend/tests/pages");
const RUN = require("./run.js");
const { CONTAINED, CONTAINED_MOVES, DWELL_MS, OPEN_CASE, PROFILES, STORED_BEFORE } = require("./scenarios.js");

const { DATA_ORIGIN, startFakeData } = await import(join(PAGES, "fakeData.mjs"));
const { SITE_ORIGIN, SITE_RELEASE, startFakeSite } = await import(join(PAGES, "fakeSite.mjs"));
const { SENTRY_DSN, startFakeSentry } = await import(join(PAGES, "fakeSentry.mjs"));
const { launchBrowser } = await import(join(PAGES, "browser.mjs"));
const { SITE_OPTIONS } = await import(join(HERE, "siteOptions.mjs"));
const { T0, makeFixtures, stateName } = await import(join(PAGES, "makeFixtures.mjs"));

export const RUNS = 7;
// The two named file states the new build is timed over. `embedded`: the files as production
// serves them from ship 2 until ship 3 (every event and team file carries the old fields, and
// past seasons' always will). `left_out`: the files after ship 3 (live seasons' event files
// without them). The earlier build always reads `embedded` files: it cannot draw the others.
export const FILE_STATES = { embedded: stateName("A", "embedded"), left_out: stateName("A", "left_out") };
// The state each build is checked over by default (the page suite's request checks).
export const BUILD_STATE = { earlier: FILE_STATES.embedded, new: FILE_STATES.left_out };
// Run by run: a cell whose new build was slower in at least this share of the paired runs,
// by a median difference above CONSISTENT_MS, is a consistent cost whatever the pass rule
// says (a spread as large as the cost widens the rule's bound past it).
export const CONSISTENT_SHARE = 6 / 7;
export const CONSISTENT_MS = 5;
// The files the earlier build reads today: state A without the two new families.
export const BASE_STATE = "A.base";
const NEW_FAMILIES = /(^|\/)(season_figures|team_figures)\//;
const IDLE_SET_KEY = "statbotics.idleSet.v1";
const DRAWN_LIMIT_MS = 45000;
const MEMORY_LIMIT = 11_000_000_000;

// --- statistics and the pass rule ---

// The q-quantile by linear interpolation between the sorted values (q in [0, 1]).
export function quantile(values, q) {
  const s = [...values].sort((a, b) => a - b);
  if (!s.length) return null;
  const at = (s.length - 1) * q;
  const lo = Math.floor(at);
  const hi = Math.ceil(at);
  return s[lo] + (s[hi] - s[lo]) * (at - lo);
}
export const median = (v) => quantile(v, 0.5);
export const iqr = (v) => (v.length ? quantile(v, 0.75) - quantile(v, 0.25) : null);

// The plan's pass rule: the new build's median is at most the earlier build's median plus the
// larger of the two interquartile ranges. A cell with a run not drawn fails.
export function judge(earlier, next) {
  const e = { median: median(earlier.times), iqr: iqr(earlier.times), runs: earlier.times.length, notDrawn: earlier.notDrawn };
  const n = { median: median(next.times), iqr: iqr(next.times), runs: next.times.length, notDrawn: next.notDrawn };
  if (e.notDrawn || n.notDrawn || e.median === null || n.median === null) return { earlier: e, new: n, bound: null, pass: false };
  const bound = e.median + Math.max(e.iqr, n.iqr);
  return { earlier: e, new: n, bound, pass: n.median <= bound };
}

// The paired runs of a cell: `earlier` and `next` map a run's number to its time; a run
// pairs the two builds' loads of that number (taken in the same round). `slower`: the runs
// in which the new build was slower; `medianDiff`: the median of new minus earlier.
export function paired(earlier, next) {
  const runs = Object.keys(earlier).filter((r) => next[r] !== undefined);
  const d = runs.map((r) => Math.round(next[r] - earlier[r]));
  return { runs: d.length, slower: d.filter((x) => x > 0).length, medianDiff: d.length ? median(d) : null };
}

export function consistentCost(p) {
  return p.runs > 0 && p.slower >= Math.ceil(p.runs * CONSISTENT_SHARE) && p.medianDiff > CONSISTENT_MS;
}

// --- expected requests ---

// One token of scenarios.js's `expect` lists as the R2 key the fake logs (without ".bin").
export function resolveToken(token, state, fx) {
  if (token === "manifest" || token.startsWith("live/") || /^(home|records|team_to_events|event_places)\//.test(token)) return token;
  if (token.startsWith("v:")) return fx.keyOf(state, token.slice(2));
  if (token.startsWith("part:")) return fx.partKeyOf(state, Number(token.slice(5)));
  throw new Error(`unknown request token ${token}`);
}

// Compares the requests seen (keys, "key 404" when answered 404) with expected tokens; returns
// { missing, unexpected } (both empty when the requests are as designed).
export function compareRequests(seen, tokens, resolve) {
  const left = [...seen];
  const missing = [];
  const take = (key, all) => {
    let n = 0;
    for (let i = left.length - 1; i >= 0; i--) {
      if (left[i] === key) {
        left.splice(i, 1);
        n += 1;
        if (!all) break;
      }
    }
    return n;
  };
  const keyOf = (t) => {
    const [tok, status] = t.split(" ");
    return resolve(tok) + (status ? ` ${status}` : "");
  };
  // Required first, so an optional token never takes a required request's place.
  for (const t of tokens.filter((t) => !t.startsWith("?") && !t.includes("|"))) {
    if (!take(keyOf(t), false)) missing.push(t);
  }
  for (const t of tokens.filter((t) => t.includes("|") && !t.startsWith("?"))) {
    const n = t.split("|").reduce((s, alt) => s + take(keyOf(alt), true), 0);
    if (!n) missing.push(t);
  }
  for (const t of tokens.filter((t) => t.startsWith("?"))) {
    for (const alt of t.slice(1).split("|")) take(keyOf(alt), true);
  }
  return { missing, unexpected: left };
}

// The tokens a build should send in one mode: the earlier build's, with what the new adds.
// `raced`: a reload's mode (inside, after) may also send any request of the cold load, as
// optional: when the store has not answered within its head start the read goes to the
// network too (the store and the network race, frontend/CLAUDE.md), which a loaded or
// throttled processor makes common.
// `files`: the file state the new build reads (FILE_STATES; the tables are written for
// `left_out`). Over `embedded` files the event file carries the old fields, so the season
// figures file the new build asks for in the event file's stage is not waited for: it may come
// either side of content drawn, or not at all for a stored copy (the page suite's
// seasonFigures.test.mjs holds those requests exactly).
export function expectedOf(spec, build, raced = null, files = "left_out") {
  const pickOne = (s) => (build === "earlier" ? s.earlier : { before: [...s.earlier.before, ...s.added.before], after: [...s.earlier.after, ...s.added.after] });
  const isSf = (t) => /season_figures/.test(t);
  const pick = (s) => {
    const p = pickOne(s);
    if (!(build === "new" && files === "embedded")) return p;
    const optional = [...new Set([...p.before, ...p.after].filter(isSf).flatMap((t) => t.replace(/^\?/, "").split("|").map((a) => "?" + a)))];
    return { before: [...p.before.filter((t) => !isSf(t)), ...optional], after: [...p.after.filter((t) => !isSf(t)), ...optional] };
  };
  const e = pick(spec);
  if (!raced) return e;
  const cold = pick(raced);
  const extra = [...cold.before, ...cold.after].map((t) => (t.startsWith("?") ? t : "?" + t.replace(/ 404$/, "")));
  const extra404 = [...cold.before, ...cold.after].filter((t) => t.endsWith(" 404")).map((t) => "?" + t);
  return { before: [...e.before, ...extra, ...extra404], after: [...e.after, ...extra, ...extra404] };
}

// Which build an export is: the new build reads the season figures file, so its code builds
// the path `season_figures/…`. The name alone is not enough: ship 1's path grammar
// (yearFromPath.ts) names the family in a regular expression and reads nothing.
export function readsSeasonFigures(outDir) {
  const dir = join(outDir, "_next/static/chunks");
  const files = [];
  const walk = (d) => {
    for (const f of readdirSync(d, { withFileTypes: true })) {
      if (f.isDirectory()) walk(join(d, f.name));
      else if (f.name.endsWith(".js")) files.push(join(d, f.name));
    }
  };
  walk(dir);
  return files.some((f) => readFileSync(f, "utf8").includes("season_figures/"));
}

// The fixture states the measurement serves: the page suite's, and the earlier build's files
// of today (state A without the new families), for the compatibility pass.
export async function containedStates() {
  const fx = await makeFixtures();
  const a = fx.states[BUILD_STATE.earlier];
  fx.states[BASE_STATE] = {
    objects: new Map([...a.objects].filter(([key]) => !NEW_FAMILIES.test(key))),
    index: a.index,
  };
  return fx;
}

// --- one browser context, as the page suite opens it ---

const DRAWN_HOOK = `(() => {
  if (window.top !== window || !window.__perf) return;
  const S = window.__perf;
  let v = S.cdDom;
  Object.defineProperty(S, "cdDom", {
    enumerable: true,
    get: () => v,
    set: (x) => {
      v = x;
      if (x !== null && window.__ctDrawn) window.__ctDrawn();
    },
  });
})();`;

// The page's clock: Date (Date.now, new Date()) shifted by an offset kept in the tab's session
// storage, so a reload keeps the clock the harness set; performance.now and every timer stay
// real. Playwright's clock, which the page suite uses, also answers performance.now from its
// own count, which runs on across the tab's documents: content drawn read from it is not the
// time from the navigation.
const CLOCK_KEY = "__containedClockOffset";
const clockScript = (initialOffset) => `(() => {
  const stored = sessionStorage.getItem(${JSON.stringify(CLOCK_KEY)});
  const off = stored === null ? ${initialOffset} : Number(stored);
  const D = Date;
  const now = () => D.now() + off;
  function ShiftedDate(...a) {
    if (!new.target) return new D(now()).toString();
    return a.length ? new D(...a) : new D(now());
  }
  ShiftedDate.prototype = D.prototype;
  ShiftedDate.now = now;
  ShiftedDate.parse = D.parse;
  ShiftedDate.UTC = D.UTC;
  window.Date = ShiftedDate;
})();`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const isIcon = (key) => /^(icons|icon_sheets)\//.test(key);

// A context with the runner's recorder and profile, the idle set already run (as the page
// suite opens it), the page clock at `clock`, and the data address's requests split at
// content drawn.
export async function openContext({ browser, data }, profile, pred, clock) {
  const env = await RUN.setupIn(browser, profile, pred);
  let drawnMark = null;
  await env.context.exposeBinding("__ctDrawn", () => {
    if (drawnMark === null) drawnMark = data.mark();
  });
  await env.context.addInitScript({ content: clockScript(clock - Date.now()) });
  await env.context.addInitScript({ content: DRAWN_HOOK });
  await env.context.addInitScript((key) => sessionStorage.setItem(key, "true"), IDLE_SET_KEY);
  let startMark = 0;
  return {
    env,
    // Sets the page's clock for its next document (a reload); the page must be on the site.
    async setClock(ms) {
      await env.page.evaluate(([k, off]) => sessionStorage.setItem(k, String(off)), [CLOCK_KEY, ms - Date.now()]);
    },
    begin() {
      startMark = data.mark();
      drawnMark = null;
    },
    // The data address's requests since begin(), before and after content drawn.
    requests() {
      const all = data.since(startMark);
      const cut = drawnMark === null ? all.length : drawnMark - startMark;
      const name = (e) => e.path.replace(/\.bin$/, "") + (e.search ? e.search.replace(/=[^&]*/g, "") : "") + (e.status === 404 ? " 404" : "");
      const keep = (list) => list.filter((e) => !isIcon(e.path)).map(name).sort();
      return { before: keep(all.slice(0, cut)), after: keep(all.slice(cut)) };
    },
    async later(ms) {
      return (await env.page.evaluate(() => Date.now())) + ms;
    },
    // A new tab for the context's next load, the store and hints kept, with nothing of the
    // site's code held: the browser's cache emptied (scripts and their compiled code) and the
    // old tab closed (its renderer's compiled scripts with it). Its page clock is `clockMs`,
    // set on a document of the site's origin that loads no code (its favicon).
    async freshTab(clockMs) {
      await env.cdp.send("Network.clearBrowserCache");
      await env.page.close();
      Object.assign(env, await RUN.setupPage(env.context, profile));
      await env.page.goto(SITE_ORIGIN + "/favicon.ico", { waitUntil: "load", timeout: 60000 });
      await this.setClock(clockMs);
    },
    close: () => env.context.close(),
  };
}

// Waits for content drawn, then for the page's reads to end (the data address quiet for
// 300 ms, at most 8 s): the background check of a settled copy starts at the page's second
// idle moment after its read.
async function drawnAndQuiet(ctx, data) {
  const cd = await RUN.waitFor(ctx.env.page, "window.__perf && window.__perf.cd", DRAWN_LIMIT_MS);
  const end = Date.now() + 8000;
  await sleep(300);
  while (Date.now() < end && !data.quiet(300)) await sleep(50);
  return cd;
}

async function record(ctx, data, base, origin) {
  const state = await RUN.pageState(ctx.env.page);
  const P = state.perf || {};
  const ok = P.cd != null;
  const text = await ctx.env.page.evaluate(() => (window.__M() || document.body).innerText);
  return { ...base, ok, cd: ok ? P.cd - (origin === "action" ? P.actionAt : 0) : null, requests: ctx.requests(), text, consoleErrors: ctx.env.consoleErrors.slice(0, 10) };
}

// One run of a load scenario: its modes in one context (cold, inside, after).
export async function runLoad(env, sc, { profile, build, run, modes = Object.keys(sc.modes) }) {
  const { data } = env;
  const ctx = await openContext(env, profile, sc.pred, T0);
  const out = [];
  try {
    for (const mode of modes) {
      if (mode === "inside") await ctx.setClock(T0 + 30_000);
      if (mode === "after") await ctx.setClock(await ctx.later(61_000));
      ctx.begin();
      try {
        if (mode === "cold") await ctx.env.page.goto(SITE_ORIGIN + sc.path, { waitUntil: "commit", timeout: 60000 });
        else await ctx.env.page.reload({ waitUntil: "commit", timeout: 60000 });
      } catch (e) {
        // A navigation that never committed is this run's result (its cell fails, not
        // drawn); the context's later modes depend on it and are not run.
        out.push({ cell: sc.id, mode, profile, build, run, ok: false, cd: null, error: String(e.message).split("\n")[0], requests: ctx.requests(), text: "" });
        break;
      }
      await drawnAndQuiet(ctx, data);
      out.push(await record(ctx, data, { cell: sc.id, mode, profile, build, run }, "load"));
    }
  } finally {
    await ctx.close();
  }
  return out;
}

// The site's scripts the load since the network recorder's reset asked for (by address), and
// how many of them never reached the network: answered from the browser's cache before this
// load. A script asked for twice in one load (a preload or prefetch, then its tag) is
// answered from the cache the second time; it counts as fetched.
function scriptsOf(ctx) {
  const all = ctx.env.net.all().filter((r) => r.url.startsWith(SITE_ORIGIN) && r.url.endsWith(".js"));
  const byUrl = new Map();
  for (const r of all) {
    const fetched = !(r.memoryCache || r.fromDiskCache);
    byUrl.set(r.url, (byUrl.get(r.url) ?? false) || fetched);
  }
  return { scripts: byUrl.size, scriptsFromCache: [...byUrl.values()].filter((fetched) => !fetched).length };
}

// The cell STORED_BEFORE (scenarios.js): the earlier build's cold load stores the event file
// (and no season figures file) over the `embedded` files, then `build` reloads past the minute
// over the same files. `useBuild` serves a build at the site's address; the caller serves its
// own build again afterwards.
export async function runStoredBefore(env, useBuild, { profile, build, run }) {
  const { data } = env;
  const sc = CONTAINED.find((s) => s.id === STORED_BEFORE.scenario);
  const base = { cell: STORED_BEFORE.id, mode: STORED_BEFORE.mode, profile, build, run };
  await useBuild("earlier");
  data.use(BUILD_STATE.earlier);
  const ctx = await openContext(env, profile, sc.pred, T0);
  try {
    await ctx.env.page.goto(SITE_ORIGIN + sc.path, { waitUntil: "commit", timeout: 60000 });
    await drawnAndQuiet(ctx, data);
    await useBuild(build);
    // The visitor returns after a deploy: whichever build is timed, its code is fetched and
    // compiled afresh (a new tab, the browser's cache emptied), as a new build's always is; the
    // store and the hints the earlier build wrote stay. Timed from the earlier build's cache,
    // the earlier build paid for no code and the new build for all of it.
    await ctx.freshTab(await ctx.later(61_000));
    ctx.begin();
    ctx.env.net.reset();
    await ctx.env.page.goto(SITE_ORIGIN + sc.path, { waitUntil: "commit", timeout: 60000 });
    await drawnAndQuiet(ctx, data);
    return [{ ...(await record(ctx, data, base, "load")), ...scriptsOf(ctx) }];
  } catch (e) {
    // A load that never committed or drew: this run fails its cell.
    return [{ ...base, ok: false, cd: null, error: String(e.message).split("\n")[0], requests: ctx.requests(), text: "" }];
  } finally {
    await ctx.close();
  }
}

// `begin` marks the start of the cell's requests, just before the timer starts.
async function chooseInMenu(page, instance, text, pred, begin) {
  // In the main column: the header's search is a menu of teams too.
  const input = page.locator(`#__next .min-h-screen > :nth-child(2) input[id^='react-select-${instance}-input']`).first();
  await input.click();
  await input.fill(text);
  await page.locator(`[id^='react-select-${instance}-option']`).first().waitFor({ timeout: 10000 });
  begin();
  await page.evaluate((spec) => {
    window.__perfArm(spec);
    window.__perfStartNow();
  }, pred);
  await page.keyboard.press("Enter");
}

// A predicate that holds only at the address a move goes to: the source page of `ev-ev` is an
// event page too, and the timer's first check runs before the router moves.
export const atPath = (to, pred) => `__P(${JSON.stringify(to.split(/[?#]/)[0])}) && (${pred})`;

async function step(page, mv, begin = () => {}) {
  if (mv.step.kind === "route") {
    begin();
    await page.evaluate(
      ({ spec, to }) => {
        window.__perfArm(spec);
        window.__perfStartNow();
        window.next.router.push(to);
      },
      { spec: atPath(mv.step.to, mv.pred), to: mv.step.to }
    );
  } else if (mv.step.kind === "link") {
    // In the main column, as a visitor's pointer: it rests on the link, then clicks it.
    const link = page.locator(`#__next .min-h-screen > :nth-child(2) ${mv.step.sel}`).first();
    await link.hover();
    await sleep(DWELL_MS);
    begin();
    await page.evaluate((spec) => {
      window.__perfArm(spec);
      window.__perfStartNow();
    }, atPath(mv.step.to, mv.pred));
    await link.click();
  } else if (mv.step.kind === "year") await chooseInMenu(page, "year-select", mv.step.label, mv.pred, begin);
  else if (mv.step.kind === "team") await chooseInMenu(page, "team-select", mv.step.team, mv.pred, begin);
  else throw new Error(`unknown step ${mv.step.kind}`);
}

// One run of a move: the source loaded cold (and the page it goes through), then the step,
// timed from the step; a warm move does it all once, reloads 61 s on, and times the second.
export async function runMove(env, mv, { profile, build, run }) {
  const { data } = env;
  const ctx = await openContext(env, profile, mv.fromPred, T0);
  const page = ctx.env.page;
  try {
    const arrive = async () => {
      if (mv.via) {
        await page.evaluate(
          ({ spec, to }) => {
            window.__perfArm(spec);
            window.__perfStartNow();
            window.next.router.push(to);
          },
          { spec: mv.viaPred, to: mv.via }
        );
        await drawnAndQuiet(ctx, data);
      }
    };
    await page.goto(SITE_ORIGIN + mv.from, { waitUntil: "commit", timeout: 60000 });
    await drawnAndQuiet(ctx, data);
    await arrive();
    if (mv.warm) {
      await step(page, mv);
      await drawnAndQuiet(ctx, data);
      await ctx.setClock(await ctx.later(61_000));
      await page.evaluate((spec) => window.__perfArm(spec), mv.fromPred);
      await page.reload({ waitUntil: "commit", timeout: 60000 });
      await drawnAndQuiet(ctx, data);
    }
    await step(page, mv, () => ctx.begin());
    await drawnAndQuiet(ctx, data);
    return [await record(ctx, data, { cell: mv.id, mode: mv.warm ? "warm" : "move", profile, build, run }, "action")];
  } catch (e) {
    // A page that never arrived or a menu that never opened: this run fails its cell.
    return [{ cell: mv.id, mode: mv.warm ? "warm" : "move", profile, build, run, ok: false, cd: null, error: String(e.message).split("\n")[0], requests: ctx.requests(), text: "" }];
  } finally {
    await ctx.close();
  }
}

// --- builds ---

function git(...args) {
  return execFileSync("git", ["-C", REPO, ...args], { encoding: "utf8" }).trim();
}

// Kept exports live in the repository's common git folder: shared by every worktree, never
// tracked, and on the checkout's file system, so node_modules can be hard-linked in.
export function cacheRoot() {
  return process.env.PAGE_LOAD_CACHE || join(git("rev-parse", "--path-format=absolute", "--git-common-dir"), "page-load-exports");
}

async function waitForMemory() {
  for (;;) {
    const used = Number(readFileSync("/sys/fs/cgroup/memory.current", "utf8"));
    if (used <= MEMORY_LIMIT) return;
    console.log(`memory in use ${(used / 1e9).toFixed(1)} GB, above ${MEMORY_LIMIT / 1e9} GB: waiting before the export`);
    await sleep(30000);
  }
}

// The test export of a commit for the fake data address, built once and kept: the commit's
// frontend from git, this checkout's node_modules linked in (hard links), `yarn export` with
// the page suite's six settings (frontend/tests/pages/run.mjs), then only `out/` is kept.
export async function exportFor(commit, { cpus } = {}) {
  const sha = git("rev-parse", `${commit}^{commit}`);
  const dir = join(cacheRoot(), sha);
  const out = join(dir, "out");
  const marker = join(out, ".page-load-export");
  const stamp = `${sha} ${DATA_ORIGIN}\n`;
  if (existsSync(marker) && readFileSync(marker, "utf8") === stamp) return { sha, out };
  const modules = join(REPO, "frontend/node_modules");
  if (!existsSync(modules)) throw new Error(`no ${modules}: run yarn install in frontend first`);
  await waitForMemory();
  const src = join(dir, "src");
  rmSync(src, { recursive: true, force: true });
  rmSync(out, { recursive: true, force: true });
  mkdirSync(src, { recursive: true });
  const tarFile = join(dir, "src.tar");
  git("archive", "--format=tar", "-o", tarFile, sha, "frontend");
  execFileSync("tar", ["-xf", tarFile, "-C", src]);
  rmSync(tarFile);
  execFileSync("cp", ["-al", modules, join(src, "frontend/node_modules")]);
  const settings = {
    PROD: "False",
    BACKEND_URL: "http://127.0.0.1:9/v3/site",
    BUCKET_URL: DATA_ORIGIN,
    RELEASE_COMMIT: SITE_RELEASE,
    SENTRY_DSN,
    SENTRY_REPORT_SHARE: "1",
  };
  const cmd = cpus ? ["taskset", ["-c", cpus, "yarn", "export"]] : ["yarn", ["export"]];
  const t = Date.now();
  const exp = spawnSync(cmd[0], cmd[1], { cwd: join(src, "frontend"), env: { ...process.env, ...settings }, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 });
  if (exp.status !== 0) {
    process.stdout.write(exp.stdout.slice(-4000) + exp.stderr.slice(-4000));
    throw new Error(`yarn export of ${sha} failed (exit ${exp.status}); its source is kept in ${src}`);
  }
  renameSync(join(src, "frontend/out"), out);
  writeFileSync(marker, stamp);
  rmSync(src, { recursive: true, force: true });
  console.log(`export of ${sha.slice(0, 12)} for ${DATA_ORIGIN}: ${((Date.now() - t) / 1000).toFixed(0)} s, kept in ${out}`);
  return { sha, out };
}

// --- the campaign ---

function parseArgs(argv) {
  const a = { runs: RUNS, profiles: ["broadband", "phone"], cells: null, compatOnly: false, states: Object.keys(FILE_STATES) };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    const v = () => argv[++i];
    if (k === "--earlier") a.earlier = v();
    else if (k === "--new") a.next = v();
    else if (k === "--new-out") a.nextOut = v();
    else if (k === "--runs") a.runs = Number(v());
    else if (k === "--profiles") a.profiles = v().split(",");
    else if (k === "--cells") a.cells = v().split(",");
    else if (k === "--export-cpus") a.cpus = v();
    else if (k === "--compat-only") a.compatOnly = true;
    else if (k === "--states") a.states = v().split(",");
    else throw new Error(`unknown argument ${k}`);
  }
  for (const p of a.profiles) if (!PROFILES[p]) throw new Error(`no profile ${p}`);
  for (const s of a.states) if (!FILE_STATES[s]) throw new Error(`no file state ${s} (${Object.keys(FILE_STATES).join(", ")})`);
  return a;
}

// The round of one run: the earlier build over `embedded` files, and the new build over each
// file state asked for, the earlier build between them.
export function seriesOf(builds, states) {
  const earlier = { build: "earlier", files: "embedded" };
  if (!builds.includes("new")) return [earlier];
  const news = states.map((files) => ({ build: "new", files }));
  return [news[0], earlier, ...news.slice(1)];
}

const fmt = (v) => (v === null || v === undefined ? "-" : String(Math.round(v)));

function cellRecords(records, cell, mode, profile, build, files) {
  return records.filter((r) => r.cell === cell && r.mode === mode && r.profile === profile && r.build === build && (build === "earlier" || r.files === files));
}

function cellTimes(records, cell, mode, profile, build, files = "embedded") {
  const rs = cellRecords(records, cell, mode, profile, build, files);
  return { times: rs.filter((r) => r.ok).map((r) => r.cd), notDrawn: rs.filter((r) => !r.ok).length };
}

// A cell's times by run, for the paired comparison.
function byRun(records, cell, mode, profile, build, files) {
  return Object.fromEntries(cellRecords(records, cell, mode, profile, build, files).filter((r) => r.ok).map((r) => [r.run, r.cd]));
}

function machineLine() {
  const [q, p] = readFileSync("/sys/fs/cgroup/cpu.max", "utf8").trim().split(/\s+/);
  const cpus = q === "max" ? "no quota" : `${Number(q) / Number(p)} CPUs`;
  return `load average ${loadavg().map((x) => x.toFixed(1)).join(" ")}, ${cpus} in the container's quota`;
}

// The request lists of each cell's first run against the design's table.
function requestLines(records, fx, cells) {
  const lines = [];
  for (const r of records.filter((r) => r.run === 1 && r.profile === records[0].profile)) {
    const modes = cells.get(r.cell);
    const spec = modes?.[r.mode];
    if (!spec) continue;
    const files = r.files ?? "embedded";
    const exp = expectedOf(spec, r.build, r.mode === "inside" || r.mode === "after" ? modes.cold : null, files);
    const state = FILE_STATES[files];
    const resolve = (t) => resolveToken(t, state, fx);
    for (const phase of ["before", "after"]) {
      const d = compareRequests(r.requests[phase], exp[phase], resolve);
      if (d.missing.length || d.unexpected.length) {
        lines.push(`requests ${r.build} (${files} files) ${r.cell} ${r.mode} ${phase} content drawn: missing [${d.missing.join(", ")}] not in the design [${d.unexpected.join(", ")}]`);
      }
    }
  }
  return lines;
}

export function expectationsByCell() {
  const m = new Map();
  for (const sc of CONTAINED) m.set(sc.id, sc.modes);
  for (const mv of CONTAINED_MOVES) m.set(mv.id, { [mv.warm ? "warm" : "move"]: mv.expect });
  m.set(STORED_BEFORE.id, { [STORED_BEFORE.mode]: STORED_BEFORE.expect });
  return m;
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  const earlierRef = args.earlier ?? git("merge-base", "origin/cph-staging", "HEAD");
  const earlier = await exportFor(earlierRef, { cpus: args.cpus });
  let next = null;
  if (args.nextOut) next = { sha: "given", out: args.nextOut };
  else if (args.next) next = await exportFor(args.next, { cpus: args.cpus });
  const outs = { earlier: earlier.out, new: next?.out };
  if (next && !readsSeasonFigures(next.out)) console.log(`warning: the new build (${next.out}) reads no season figures file; is it the readers' build?`);
  if (readsSeasonFigures(earlier.out)) console.log(`warning: the earlier build (${earlier.sha.slice(0, 12)}) reads the season figures file`);

  const fx = await containedStates();
  const data = await startFakeData(fx.states).catch((e) => {
    if (e.code === "EADDRINUSE") throw new Error(`the fakes' port ${e.port} is taken: a page suite (yarn test:pages) or another measurement is running; run again when it ends`);
    throw e;
  });
  const sentry = await startFakeSentry();
  const browser = await launchBrowser();
  RUN.setTarget({ site: SITE_ORIGIN, data: DATA_ORIGIN });
  let site = null;
  const useBuild = async (build) => {
    if (site) await site.close();
    site = await startFakeSite(outs[build], SITE_OPTIONS);
  };
  const env = { browser, data };
  const records = [];
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const dir = join(HERE, "data/contained", stamp);
  mkdirSync(dir, { recursive: true });
  const keep = (rs) => {
    for (const r of rs) {
      records.push(r);
      writeFileSync(join(dir, `${r.build}__${r.files}__${r.cell}__${r.mode}__${r.profile}__r${r.run}.json`), JSON.stringify(r, null, 1));
    }
  };
  console.log(`contained page-load measurement: earlier ${earlier.sha.slice(0, 12)}, new ${next ? next.sha.slice(0, 12) : "none"}; ${machineLine()}`);
  console.log("Timings are evidence only from an otherwise idle processor; on a loaded machine they are not.");
  try {
    const pick = (list) => (args.cells ? list.filter((c) => args.cells.includes(c.id)) : list);
    const builds = next ? ["earlier", "new"] : ["earlier"];

    // The compatibility pass: the earlier build over the `embedded` files draws every page
    // with the values it draws over today's files.
    await useBuild("earlier");
    const compat = [];
    for (const sc of pick(CONTAINED)) {
      const got = {};
      for (const state of [BUILD_STATE.earlier, BASE_STATE]) {
        data.use(state);
        const [r] = await runLoad(env, sc, { profile: "direct", build: "earlier", run: 0, modes: ["cold"] });
        got[state] = r;
      }
      const a = got[BUILD_STATE.earlier];
      const b = got[BASE_STATE];
      compat.push({ cell: sc.id, same: a.ok && b.ok && a.text === b.text, drawn: a.ok && b.ok });
    }
    if (!args.compatOnly) {
      // The earlier build over the `left_out` files, once: it cannot draw the pages whose
      // old fields are gone; the line shows the measurement sees a page not drawn.
      if (!next) {
        data.use(BUILD_STATE.new);
        for (const sc of pick(CONTAINED)) {
          const [r] = await runLoad(env, sc, { profile: "direct", build: "earlier-on-left-out", run: 0, modes: ["cold"] });
          console.log(`earlier build over the left_out files: ${sc.id} ${r.ok ? "drawn" : "not drawn"}`);
        }
      }
      // One round a run: the earlier build between the new build's two file states, the order
      // turned round every other run, so neither state sits always further from the earlier
      // build's loads it is paired with.
      const series = seriesOf(builds, args.states);
      for (let run = 1; run <= args.runs; run++) {
        for (const { build, files } of run % 2 ? series : [...series].reverse()) {
          await useBuild(build);
          data.use(FILE_STATES[files]);
          const tag = (rs) => keep(rs.map((r) => ({ ...r, files })));
          for (const profile of args.profiles) {
            for (const sc of pick(CONTAINED)) tag(await runLoad(env, sc, { profile, build, run }));
            for (const mv of pick(CONTAINED_MOVES)) tag(await runMove(env, mv, { profile, build, run }));
            // The open case holds the season figures file a joined page waits for: over
            // `embedded` files the new build waits for none.
            if (files === "left_out" || build === "earlier") {
              if (!args.cells || args.cells.includes(OPEN_CASE.scenario)) {
                data.waitMs(OPEN_CASE.key, OPEN_CASE.waitMs);
                try {
                  const sc = CONTAINED.find((s) => s.id === OPEN_CASE.scenario);
                  const rs = await runLoad(env, sc, { profile, build, run, modes: [OPEN_CASE.mode] });
                  tag(rs.map((r) => ({ ...r, cell: "open-case" })));
                } finally {
                  data.waitMs(OPEN_CASE.key, 0);
                }
              }
            }
            // A browser that visited before ship 2 reads `embedded` files whatever the state.
            if (files === "embedded" && (!args.cells || args.cells.includes(STORED_BEFORE.id))) {
              try {
                tag(await runStoredBefore(env, useBuild, { profile, build, run }));
              } finally {
                await useBuild(build);
                data.use(FILE_STATES[files]);
              }
            }
          }
        }
        console.log(`run ${run} of ${args.runs} done`);
      }
    }
    report({ records, compat, fx, args, builds, dir });
  } finally {
    if (site) await site.close();
    await browser.close();
    await sentry.close();
    await data.close();
  }
}

function report({ records, compat, fx, args, builds, dir }) {
  const lines = [];
  lines.push("");
  lines.push(`Contained page-load measurement, ${machineLine()}.`);
  lines.push("Timings are evidence only from an otherwise idle processor; on a loaded machine they are not.");
  lines.push("Content drawn in ms (median, interquartile range in brackets); pass: new median <= earlier median + the larger IQR.");
  lines.push(`Run by run: slower, the paired runs in which the new build was slower; diff, their median difference in ms; COST: slower in at least ${Math.round(CONSISTENT_SHARE * 7)} of 7 runs by a median above ${CONSISTENT_MS} ms, a consistent cost whatever the pass rule says.`);
  const cells = [];
  for (const sc of CONTAINED) for (const mode of Object.keys(sc.modes)) cells.push([sc.id, mode]);
  for (const mv of CONTAINED_MOVES) cells.push([mv.id, mv.warm ? "warm" : "move"]);
  cells.push([STORED_BEFORE.id, STORED_BEFORE.mode]);
  const states = builds.includes("new") ? args.states : [null];
  const summary = [];
  for (const files of states) {
    lines.push("");
    lines.push(files ? `The new build over the ${files} files (the earlier build over the embedded files):` : "The earlier build alone:");
    const head = ["cell", "mode", "profile", "earlier", "new", "bound", "verdict", "slower", "diff", ""];
    const rows = [];
    let failed = 0;
    const costs = [];
    for (const profile of args.profiles) {
      for (const [cell, mode] of cells) {
        const e = cellTimes(records, cell, mode, profile, "earlier");
        if (!e.times.length && !e.notDrawn) continue;
        if (files) {
          const n = cellTimes(records, cell, mode, profile, "new", files);
          if (!n.times.length && !n.notDrawn) continue;
          const j = judge(e, n);
          const p = paired(byRun(records, cell, mode, profile, "earlier"), byRun(records, cell, mode, profile, "new", files));
          const cost = consistentCost(p);
          if (!j.pass) failed += 1;
          if (cost) costs.push(`${cell} ${mode} ${profile} (${p.slower} of ${p.runs}, ${fmt(p.medianDiff)} ms)`);
          rows.push([cell, mode, profile, `${fmt(j.earlier.median)} (${fmt(j.earlier.iqr)})${j.earlier.notDrawn ? ` ${j.earlier.notDrawn} not drawn` : ""}`, `${fmt(j.new.median)} (${fmt(j.new.iqr)})${j.new.notDrawn ? ` ${j.new.notDrawn} not drawn` : ""}`, fmt(j.bound), j.pass ? "pass" : "FAIL", `${p.slower}/${p.runs}`, (p.medianDiff > 0 ? "+" : "") + fmt(p.medianDiff), cost ? "COST" : ""]);
        } else {
          rows.push([cell, mode, profile, `${fmt(median(e.times))} (${fmt(iqr(e.times))})${e.notDrawn ? ` ${e.notDrawn} not drawn` : ""}`, "-", "-", "-", "-", "-", ""]);
        }
      }
    }
    const widths = head.map((h, i) => Math.max(h.length, ...rows.map((r) => r[i].length)));
    const line = (r) => r.map((c, i) => c.padEnd(widths[i])).join("  ").trimEnd();
    lines.push(line(head));
    for (const r of rows) lines.push(line(r));
    if (files) {
      lines.push(`${files} files: ${rows.length - failed} of ${rows.length} cells pass the rule; consistent cost in ${costs.length}${costs.length ? ": " + costs.join("; ") : ""}.`);
      summary.push(`${files}: ${failed} failing the rule, ${costs.length} with a consistent cost`);
    }
  }
  lines.push("");
  if (summary.length) lines.push(`Summary: ${summary.join("; ")}. A failing or costly cell is run again on an idle processor (--cells <id>).`);
  for (const r of records.filter((r) => r.error)) lines.push(`not measured: ${r.build} ${r.cell} ${r.mode} ${r.profile} run ${r.run}: ${r.error}`);
  lines.push("");
  lines.push(`The open case (not judged): the season figures file held ${OPEN_CASE.waitMs} ms on ${OPEN_CASE.scenario} ${OPEN_CASE.mode}.`);
  for (const profile of args.profiles) {
    for (const build of builds) {
      const held = cellTimes(records, "open-case", OPEN_CASE.mode, profile, build, "left_out");
      const plain = cellTimes(records, OPEN_CASE.scenario, OPEN_CASE.mode, profile, build, "left_out");
      if (!held.times.length && !held.notDrawn) continue;
      lines.push(`  ${build} ${profile}: held ${fmt(median(held.times))} (${fmt(iqr(held.times))}), not held ${fmt(median(plain.times))} (${fmt(iqr(plain.times))})`);
    }
  }
  lines.push("");
  const sameCount = compat.filter((c) => c.same).length;
  lines.push(`Compatibility pass: the earlier build draws ${sameCount} of ${compat.length} pages with the same values over the embedded files as over today's.`);
  for (const c of compat.filter((c) => !c.same)) lines.push(`  differs: ${c.cell}${c.drawn ? "" : " (not drawn)"}`);
  const req = requestLines(records, fx, expectationsByCell());
  lines.push(req.length ? "Requests not as the design's table says (first run of each cell):" : "Requests: every cell's first run as the design's table says.");
  for (const l of req) lines.push(`  ${l}`);
  lines.push(`Records: ${dir}`);
  console.log(lines.join("\n"));
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  main().catch((e) => {
    console.error(e);
    process.exit(1);
  });
}
