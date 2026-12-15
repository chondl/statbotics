// The page collector (requirements F13.6): the only code that sends error reports from a
// page, to Sentry. It reports two things: an error the page's code did not catch, and every
// status line a page shows, with the prepared file's path and the answer's status.
//
// Before the page's content is drawn only the keeper runs: a few lines inline in every
// page's head (keeperScript, put there by _document.tsx) that push uncaught errors and
// rejections to window.__statbotics_errors. _app.tsx calls startErrorReports after the
// window's load event, once the page's content is drawn and painted (ContentDrawn, see
// core/contentDrawn.ts); only then is Sentry's library loaded, as one of the site's own script files, and what was
// kept is sent.
//
// Limits, so that one page bug cannot spend the month's allowance (5,000 errors): a browser
// reports only when its draw, a number in [0, 1) drawn once and kept in localStorage, is
// below SENTRY_REPORT_SHARE; one report per distinct error per UTC day; at most 5 reports
// per page load. A report carries no cookie, no visitor and no request headers; it names the
// page by its path and query string (tag `page`, no fragment). What a report's title and
// tags say follows the report rule (docs/superpowers/rig/deploy/DEPLOY.md, "What a report
// says"): a status line is titled `Page could not load its data: <file> answered <status>`.
//
// Import-free, erasable TypeScript: Sentry's library and the build settings come in by
// dynamic import when reports start, so node --test loads this module and injects both.
import type * as SentryBrowser from "@sentry/browser";

export const KEEPER_MAX_BYTES = 400;
export const ERRORS_GLOBAL = "__statbotics_errors";
export const DRAW_KEY = "statbotics.errors.v1:draw";
export const SENT_KEY = "statbotics.errors.v1:sent";
export const REPORTS_PER_LOAD = 5;

type SentryLib = Pick<typeof SentryBrowser, "init" | "captureException" | "captureMessage">;
type StorageLike = {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
};
type Queue = { push(item: unknown): unknown };

export type ErrorReportSettings = { dsn: string; release: string; share: number };

export type ErrorReportDeps = {
  settings: () => Promise<ErrorReportSettings>;
  loadSentry: () => Promise<SentryLib>;
  // localStorage; it may be null or throw (blocked in private browsing).
  storage: () => StorageLike | null;
  now: () => number;
  random: () => number;
  // The window: where the keeper keeps errors (ERRORS_GLOBAL).
  global: { [key: string]: unknown };
  // The page's path and query string (location.pathname + location.search); anything from a
  // "#" on is cut off.
  page: () => string;
  // The window's addEventListener, for pagehide and pageshow.
  listen: (type: "pagehide" | "pageshow", listener: () => void) => void;
  // Tests only: Sentry's transport.
  transport?: unknown;
};

// What a page reports, with the page it was on when the report was made (the report rule:
// docs/superpowers/rig/deploy/DEPLOY.md, "What a report says").
type Report =
  | { error: unknown; kind: "uncaught-error" | "caught-error"; page: string }
  | { path: string; status: string; page: string };

// The first thing to do about a status line, the report's second line.
export const STATUS_LINE_FIRST_STEP = "First step: open the page; run `make check-prepared`.";

// A status line's title: Sentry titles the issue by the message's first line.
export function statusLineTitle(path: string, status: string): string {
  const answer = status === "network" ? "got no answer" : `answered ${status}`;
  return `Page could not load its data: ${path} ${answer}`;
}

// The keeper: inline in every page's head, before the early-read script. It keeps the error
// (or the message of a cross-origin "Script error.") and the rejection's reason; it reads
// the list at each event, so a collector that has taken it over receives what comes later.
export function keeperScript(): string {
  return (
    `(function(w){var k=${JSON.stringify(ERRORS_GLOBAL)};w[k]=w[k]||[];` +
    "function p(x){w[k].push(x)}" +
    'w.addEventListener("error",function(e){p(e.error||e.message)});' +
    'w.addEventListener("unhandledrejection",function(e){p(e.reason)})})(window)'
  );
}

// What is sent of an event: no visitor, and of the request only the page's address with its
// query string and without its fragment (no headers, no cookies). The site's query strings
// name the data shown (a season, a filter) and carry nothing personal (owner, Tue 12-15).
export function scrubEvent<E extends { user?: unknown; request?: { url?: string } }>(event: E): E {
  delete event.user;
  if (event.request) {
    const url = event.request.url;
    const request: { url?: string } = {};
    if (typeof url === "string") request.url = url.split("#")[0];
    event.request = request;
  }
  return event;
}

// An object is described by its tag, never by String(): an object with no prototype, or
// one whose toString throws, would throw here and lose every report after it.
const describe = (error: unknown) =>
  error instanceof Error
    ? `${error.name}: ${error.message}`
    : typeof error === "object" && error !== null
      ? Object.prototype.toString.call(error)
      : String(error);

function fingerprintOf(r: Report): string[] {
  return "path" in r ? ["status-line", r.path, r.status] : ["error", describe(r.error)];
}

export function makeErrorReports(deps: ErrorReportDeps) {
  let started = false;
  let sentry: SentryLib | null = null;
  let stopped = false;
  let draw: number | null = null;
  let sentThisLoad = 0;
  const waiting: Report[] = [];
  // Fingerprints sent today by this page load, for when storage cannot keep them.
  const sentHere = new Map<string, string>();
  // Whether the page is being left. Leaving a page (a link that loads a new document, a
  // reload, closing the tab) makes the browser cancel the page's fetches, and the reader
  // sees a rejected fetch as a read with no answer ("network"); such a read was abandoned
  // by the browser, not lost, and is not reported. pagehide comes before the cancelling;
  // pageshow is a page the browser kept and shows again.
  let leaving = false;
  deps.listen("pagehide", () => {
    leaving = true;
  });
  deps.listen("pageshow", () => {
    leaving = false;
  });
  const pagePath = () => deps.page().split("#")[0];

  // A value kept in localStorage, as JSON. Blocked or full storage (private browsing), or a
  // value that does not parse, keeps nothing: the draw is then made per page load and the
  // daily limit holds per page load (interfaces 5.4).
  function readStored(key: string): unknown {
    try {
      const s = deps.storage();
      const text = s ? s.getItem(key) : null;
      return text === null ? undefined : JSON.parse(text);
    } catch (e) {
      return undefined;
    }
  }

  function writeStored(key: string, value: unknown): void {
    try {
      const s = deps.storage();
      if (s) s.setItem(key, JSON.stringify(value));
    } catch (e) {
      // Kept for this page load only (sentHere, draw).
    }
  }

  function browserDraw(): number {
    if (draw !== null) return draw;
    const stored = readStored(DRAW_KEY);
    if (typeof stored === "number" && stored >= 0 && stored < 1) {
      draw = stored;
    } else {
      draw = deps.random();
      writeStored(DRAW_KEY, draw);
    }
    return draw;
  }

  // Whether a report may be sent now, counting it when it may.
  function allowed(fingerprint: string[]): boolean {
    if (sentThisLoad >= REPORTS_PER_LOAD) return false;
    const day = new Date(deps.now()).toISOString().slice(0, 10);
    const key = JSON.stringify(fingerprint);
    const today = new Map<string, string>();
    const stored = readStored(SENT_KEY);
    if (stored && typeof stored === "object") {
      for (const [k, v] of Object.entries(stored)) if (v === day) today.set(k, day);
    }
    sentHere.forEach((v, k) => v === day && today.set(k, day));
    if (today.has(key)) return false;
    today.set(key, day);
    sentHere.set(key, day);
    writeStored(SENT_KEY, Object.fromEntries(today));
    sentThisLoad += 1;
    return true;
  }

  function send(r: Report) {
    if (!sentry) return;
    const fingerprint = fingerprintOf(r);
    if (!allowed(fingerprint)) return;
    if ("path" in r) {
      sentry.captureMessage(`${statusLineTitle(r.path, r.status)}\n${STATUS_LINE_FIRST_STEP}`, {
        level: "error",
        tags: { part: "pages", kind: "status-line", subject: r.path, status: r.status, page: r.page },
        fingerprint,
      });
    } else {
      // An error is titled by its own type and message, and keeps its own stack trace.
      sentry.captureException(r.error, { tags: { part: "pages", kind: r.kind, page: r.page } });
    }
  }

  function offer(r: Report) {
    if (stopped) return;
    if (leaving && "path" in r && r.status === "network") return;
    if (sentry) send(r);
    else waiting.push(r);
  }

  const uncaught = (error: unknown): Report => ({ error, kind: "uncaught-error", page: pagePath() });

  // The keeper's list is taken over: what it kept is offered, and later errors come here.
  function takeKept(): unknown {
    const kept = deps.global[ERRORS_GLOBAL];
    const queue: Queue = { push: (error: unknown) => offer(uncaught(error)) };
    deps.global[ERRORS_GLOBAL] = queue;
    return kept;
  }

  async function start(): Promise<void> {
    if (started) return;
    started = true;
    const settings = await deps.settings();
    if (!settings.dsn || !(browserDraw() < settings.share)) {
      // A local build, or a browser outside the share: nothing is loaded or sent.
      stopped = true;
      waiting.length = 0;
      takeKept();
      return;
    }
    const lib = await deps.loadSentry();
    const options: Parameters<SentryLib["init"]>[0] = {
      dsn: settings.dsn,
      release: settings.release,
      // Sentry's library 11 replaced `sendDefaultPii` with this switchboard: nothing of the
      // visitor, no cookie, no header, and no address of the library's own collecting (the
      // collector names the page itself, in the tag `page`).
      dataCollection: {
        userInfo: false,
        cookies: false,
        httpHeaders: false,
        urlQueryParams: false,
      },
      defaultIntegrations: false,
      integrations: [],
      // Sentry's library 11 attaches a synthetic stack trace (where the report was made) to
      // a message and to a thrown value that has none; Sentry then titles the issue by that
      // stack's top function (`send`). Errors keep their own stack traces.
      attachStacktrace: false,
      beforeSend: (event) => scrubEvent(event),
    };
    if (deps.transport) options.transport = deps.transport as typeof options.transport;
    lib.init(options);
    sentry = lib;
    const kept = takeKept();
    if (Array.isArray(kept)) for (const error of kept) send(uncaught(error));
    for (const r of waiting.splice(0)) send(r);
  }

  return {
    reportStatusLine(path: string, httpStatus: number | null): void {
      offer({ path, status: httpStatus === null ? "network" : String(httpStatus), page: pagePath() });
    },
    // An error the page's code caught where it shows a status line in place of a part it
    // could not draw (the home page's Contain): sent like an uncaught one, under the limits.
    reportCaughtError(error: unknown): void {
      offer({ error, kind: "caught-error", page: pagePath() });
    },
    start,
  };
}

let instance: ReturnType<typeof makeErrorReports> | null = null;

function collector() {
  if (!instance) {
    instance = makeErrorReports({
      settings: async () => {
        const c = await import("../constants");
        return { dsn: c.SENTRY_DSN, release: c.RELEASE_COMMIT, share: c.SENTRY_REPORT_SHARE };
      },
      loadSentry: () => import("@sentry/browser"),
      storage: () => window.localStorage,
      now: () => Date.now(),
      random: () => Math.random(),
      global: window as unknown as { [key: string]: unknown },
      page: () => window.location.pathname + window.location.search,
      listen: (type, listener) => window.addEventListener(type, listener),
    });
  }
  return instance;
}

// A status line a page shows: kept until reports start, then sent (DataStatus calls it).
export function reportStatusLine(path: string, httpStatus: number | null): void {
  collector().reportStatusLine(path, httpStatus);
}

// An error a part of a page caught and replaced with its status line: kept until reports
// start, then sent (the home page's Contain calls it).
export function reportCaughtError(error: unknown): void {
  collector().reportCaughtError(error);
}

// Called by _app.tsx once the page's content is drawn: loads Sentry's library and sends what
// was kept. A failure to load it stays an unhandled rejection in the console.
export function startErrorReports(): void {
  void collector().start();
}
