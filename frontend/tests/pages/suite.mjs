// What every test file of the page suite shares: the fixtures, the two fake addresses and
// one Chromium, started once per run (the suite runs with --test-isolation=none, so every
// file imports this one module instance), and the helpers that load a page and read what
// happened.
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { after } from "node:test";
import { fileURLToPath } from "node:url";

import { launchBrowser } from "./browser.mjs";
import { DATA_ORIGIN, startFakeData } from "./fakeData.mjs";
import { SENTRY_ORIGIN, startFakeSentry } from "./fakeSentry.mjs";
import { SITE_ORIGIN, SITE_RELEASE, startFakeSite } from "./fakeSite.mjs";
import { makeFixtures } from "./makeFixtures.mjs";

export const OUT_DIR = fileURLToPath(new URL("../../out", import.meta.url));
const PROBE = readFileSync(new URL("./pageProbe.js", import.meta.url), "utf8");
const DRAWN_LIMIT_MS = 20000;
// waitQuiet: idle moments per round, the pause between rounds (not a pass criterion), and
// its bound (it returns at the bound; a later assertion then names what is missing).
const IDLE_DEPTH = 3;
const ROUND_MS = 50;
const SETTLE_LIMIT_MS = 20000;

// Objects the request lists leave out: icon sheets, sheet indexes and data-URI icon files
// (their own tests are in firstLoad.test.mjs).
export const isIconRequest = (path) => /^(icons|icon_sheets)\//.test(path);

// Every request to Google Analytics from any page any test opens (the site has none).
export const analyticsSeen = [];
const ANALYTICS = /^https?:\/\/([a-z0-9-]+\.)*(googletagmanager|google-analytics)\.com\//;

function checkExport() {
  const app = existsSync(`${OUT_DIR}/_next/static/chunks/pages`)
    ? readdirSync(`${OUT_DIR}/_next/static/chunks/pages`).find((f) => f.startsWith("_app-"))
    : null;
  const text = app ? readFileSync(`${OUT_DIR}/_next/static/chunks/pages/${app}`, "utf8") : "";
  if (!text.includes(DATA_ORIGIN)) {
    throw new Error(
      `frontend/out is not an export built for the fake data address ${DATA_ORIGIN}; run yarn test:pages`
    );
  }
}

let shared = null;

export function suite() {
  if (!shared) shared = start();
  return shared;
}

async function start() {
  checkExport();
  const fx = await makeFixtures();
  // What started is closed after the run, also when a later start fails (a port in use):
  // an open server would keep the run's process alive.
  const started = [];
  after(async () => {
    for (const s of started.reverse()) await s.close();
  });
  const data = await startFakeData(fx.states);
  started.push(data);
  const site = await startFakeSite(OUT_DIR);
  started.push(site);
  const sentry = await startFakeSentry();
  started.push(sentry);
  const browser = await launchBrowser();
  started.push(browser);
  return { fx, data, site, sentry, browser, open: (opts) => openPage({ data, site, browser }, opts) };
}

// A phone: a narrow touch screen.
export const PHONE = { viewport: { width: 390, height: 800 }, hasTouch: true, isMobile: true };

// The tab's mark that its visit had its idle set (src/api/idleSet.ts).
const IDLE_SET_KEY = "statbotics.idleSet.v1";

// A new browser context (an empty store, an empty HTTP cache) with one page. Requests to any
// address other than the two fakes cannot leave the container (no name resolves) and are
// recorded in `outside`. `context`: options of the browser context (PHONE). `idleSet`: the
// visit has its idle set still to come; by default it is a visit whose idle set already ran,
// so a test's request lists hold the page's own reads (the idle set's own page test is
// idleSet.test.mjs).
async function openPage({ data, site, browser }, { context: contextOptions, idleSet = false } = {}) {
  const context = await browser.newContext({
    viewport: { width: 1280, height: 900 },
    ...contextOptions,
  });
  if (!idleSet) await context.addInitScript((key) => sessionStorage.setItem(key, "true"), IDLE_SET_KEY);
  const outside = [];
  let pageRequests = [];
  let drawnAt = null;
  // Requests to the site address (paths), and how many came before content drawn.
  let siteRequests = [];
  let siteDrawnAt = null;
  let drawnWaiter = null;
  await context.exposeBinding("__psDrawn", () => {
    drawnAt = pageRequests.length;
    siteDrawnAt = siteRequests.length;
    if (drawnWaiter) drawnWaiter();
  });
  await context.addInitScript(PROBE);
  const page = await context.newPage();
  page.on("request", (req) => {
    const url = req.url();
    if (ANALYTICS.test(url)) analyticsSeen.push(url);
    if (url.startsWith(DATA_ORIGIN + "/")) pageRequests.push(url.slice(DATA_ORIGIN.length + 1));
    else if (url.startsWith(SITE_ORIGIN + "/")) siteRequests.push(url.slice(SITE_ORIGIN.length));
    if (
      !url.startsWith(DATA_ORIGIN + "/") &&
      !url.startsWith(SITE_ORIGIN + "/") &&
      !url.startsWith("data:") &&
      !url.startsWith("blob:")
    ) {
      outside.push(url);
    }
  });

  // Loads an address at a clock time and waits for content drawn and for the page to go
  // quiet. `how`: "goto" (a navigation) or "reload".
  async function load(path, { clock, how = "goto", settle = true } = {}) {
    if (clock !== undefined) await setClock(clock);
    return run(path, settle, async () => {
      if (how === "reload") await page.reload({ waitUntil: "commit" });
      else await page.goto(SITE_ORIGIN + path, { waitUntil: "commit" });
    });
  }

  // A move inside the site, as a click on a link makes it: the page's router goes to the
  // address with no document load, and content drawn is taken anew at that address.
  async function inSite(path, { settle = true } = {}) {
    return run(path, settle, () =>
      page.evaluate((p) => {
        window.__ps.drawn = null;
        window.__ps.expect = p.split(/[?#]/)[0];
        window.next.router.push(p);
      }, path)
    );
  }

  // A click on a link of the page (a locator), as the visitor makes it: the press, the
  // release and the page's router move; content drawn is taken anew at the address.
  async function click(link, path, { settle = true } = {}) {
    return run(path, settle, async () => {
      await page.evaluate((p) => {
        window.__ps.drawn = null;
        window.__ps.expect = p.split(/[?#]/)[0];
      }, path);
      await link.click();
    });
  }

  async function run(path, settle, go) {
    const dataMark = data.mark();
    const siteMark = site.mark();
    pageRequests = [];
    drawnAt = null;
    siteRequests = [];
    siteDrawnAt = null;
    const drawn = new Promise((resolve, reject) => {
      const timer = setTimeout(
        () => reject(new Error(`content was not drawn on ${path} within ${DRAWN_LIMIT_MS} ms`)),
        DRAWN_LIMIT_MS
      );
      drawnWaiter = () => {
        clearTimeout(timer);
        resolve();
      };
    });
    await go();
    await drawn;
    if (settle) await waitQuiet();
    const out = readCase(dataMark, siteMark);
    out.dropped = settle ? await page.evaluate(() => window.__ps.earlyDropped.splice(0)) : [];
    return out;
  }

  let clockInstalled = false;
  async function setClock(ms) {
    if (!clockInstalled) {
      await context.clock.install({ time: ms });
      clockInstalled = true;
    } else {
      await context.clock.setSystemTime(ms);
    }
  }

  // Waits until the page's own work is over: after IDLE_DEPTH idle moments, each asked for
  // inside the one before (the background check of a settled copy starts at the second
  // idle moment after its read), the page has no fetch unsettled and started none since
  // the previous round, and the data address has none in flight. It follows the page's
  // order of work, not a stretch of real time without requests, which a loaded machine
  // can leave between a draw and the check that follows it.
  async function waitQuiet() {
    const end = Date.now() + SETTLE_LIMIT_MS;
    let last = -1;
    while (Date.now() < end) {
      const s = await page.evaluate(
        (depth) =>
          new Promise((r) => {
            const idle = (n) => requestIdleCallback(() => (n > 1 ? idle(n - 1) : r()));
            idle(depth);
          }).then(() => ({ open: window.__ps.fetchesOpen, total: window.__ps.fetches })),
        IDLE_DEPTH
      );
      if (s.open === 0 && s.total === last && data.quiet(0)) return;
      last = s.open === 0 ? s.total : -1;
      await new Promise((r) => setTimeout(r, ROUND_MS));
    }
  }

  // What the fake data address received in this case, split at content drawn. A request
  // the page sent before content drawn is matched to the fake's log by its path; requests
  // the browser answered from its own cache never reach the fake and are not listed.
  function readCase(dataMark, siteMark) {
    const before = [];
    const afterList = [];
    const sentBefore = pageRequests.slice(0, drawnAt ?? pageRequests.length);
    for (const e of data.since(dataMark)) {
      const i = sentBefore.indexOf(e.path + (e.search ?? ""));
      // A query string is listed by its name alone (`manifest?fresh`): its value is a time.
      const query = e.search ? e.search.replace(/=[^&]*/g, "") : "";
      const item = { path: e.path.replace(/\.bin$/, "") + query, status: e.status };
      if (i >= 0) {
        sentBefore.splice(i, 1);
        before.push(item);
      } else afterList.push(item);
    }
    const siteSplit = siteDrawnAt ?? siteRequests.length;
    return {
      before,
      after: afterList,
      site: site.since(siteMark),
      // Paths the page asked of the site address before content drawn, and after it.
      siteBefore: siteRequests.slice(0, siteSplit),
      siteAfter: siteRequests.slice(siteSplit),
    };
  }

  const probe = () => page.evaluate(() => window.__ps);

  // The page's clock `ms` from now. The clock runs from each time it is set, so the page
  // read its files some time after the clock time a load was given, more on a slow
  // machine: "after the minute" is measured from the page's clock now, never from the
  // clock time given to the earlier load, or a copy read late is still inside its minute.
  const later = async (ms) => (await page.evaluate(() => Date.now())) + ms;

  return {
    context,
    page,
    outside,
    load,
    inSite,
    click,
    setClock,
    waitQuiet,
    probe,
    later,
    // Every test closes its page in a finally: whatever it held or set to fail at the fake
    // data address is undone then, so a failing test leaves nothing for the next one.
    close: async () => {
      data.reset();
      await context.close();
    },
  };
}

// A request list as the tests compare it: sorted (requests sent together arrive in any
// order), each "path", or "path 404" for a request answered 404.
export function listed(items, exclude = () => false) {
  return items
    .filter((i) => !isIconRequest(i.path) && !exclude(i.path))
    .map((i) => (i.status === 404 ? `${i.path} 404` : i.path))
    .sort();
}

export { DATA_ORIGIN, SENTRY_ORIGIN, SITE_ORIGIN, SITE_RELEASE };
