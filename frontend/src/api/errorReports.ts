// The page collector (requirements F13.6): the only code that sends error reports from a
// page, to Sentry. It reports two things: an error the page's code did not catch, and every
// status line a page shows, with the prepared file's path and the answer's status.
//
// Before the page's content is drawn only the keeper runs: a few lines inline in every
// page's head (keeperScript, put there by _document.tsx) that push uncaught errors and
// rejections to window.__statbotics_errors. _app.tsx calls startErrorReports after the
// window's load event, once the page's first reads are done, at the next idle moment; only
// then is Sentry's library loaded, as one of the site's own script files, and what was
// kept is sent.
//
// Limits, so that one page bug cannot spend the month's allowance (5,000 errors): a browser
// reports only when its draw, a number in [0, 1) drawn once and kept in localStorage, is
// below SENTRY_REPORT_SHARE; one report per distinct error per UTC day; at most 5 reports
// per page load. A report carries no cookie, no visitor and no request headers.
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
  // Tests only: Sentry's transport.
  transport?: unknown;
};

type Report = { error: unknown } | { path: string; status: string };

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

// What is sent of an event: no visitor, and of the request only the page's address with
// its query string, which carries no personal data and no secret (no headers, no cookies).
export function scrubEvent<E extends { user?: unknown; request?: { url?: string } }>(event: E): E {
  delete event.user;
  if (event.request) {
    const url = event.request.url;
    const request: { url?: string } = {};
    if (typeof url === "string") request.url = url;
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
      sentry.captureMessage(`status line: ${r.path}`, {
        level: "error",
        tags: { path: r.path, status: r.status },
        fingerprint,
      });
    } else {
      sentry.captureException(r.error);
    }
  }

  function offer(r: Report) {
    if (stopped) return;
    if (sentry) send(r);
    else waiting.push(r);
  }

  // The keeper's list is taken over: what it kept is offered, and later errors come here.
  function takeKept(): unknown {
    const kept = deps.global[ERRORS_GLOBAL];
    const queue: Queue = { push: (error: unknown) => offer({ error }) };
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
      // visitor, no cookie, no header; an address keeps its query string.
      dataCollection: {
        userInfo: false,
        cookies: false,
        httpHeaders: false,
        urlQueryParams: true,
      },
      defaultIntegrations: false,
      integrations: [],
      beforeSend: (event) => scrubEvent(event),
    };
    if (deps.transport) options.transport = deps.transport as typeof options.transport;
    lib.init(options);
    sentry = lib;
    const kept = takeKept();
    if (Array.isArray(kept)) for (const error of kept) send({ error });
    for (const r of waiting.splice(0)) send(r);
  }

  return {
    reportStatusLine(path: string, httpStatus: number | null): void {
      offer({ path, status: httpStatus === null ? "network" : String(httpStatus) });
    },
    // An error the page's code caught where it shows a status line in place of a part it
    // could not draw (the home page's Contain): sent like an uncaught one, under the limits.
    reportCaughtError(error: unknown): void {
      offer({ error });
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
