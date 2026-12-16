// The page collector (requirements F13.6): the only code that sends error reports from a
// page, to Sentry. It reports two things: an error the page's code did not catch, and every
// status line a page shows, with the prepared file's path and the answer's status.
//
// Before the page's content is drawn only the keeper runs: a few lines inline in every
// page's head (keeperScript, put there by _document.tsx) that push each `error` and
// `unhandledrejection` event, with its kind, to window.__statbotics_errors; the collector
// reads what arrived later (uncaughtOf). _app.tsx calls startErrorReports after the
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
  | { path: string; status: string; page: string; read?: ReadNote };

// What a failed read asked for (core/fetched.ts ReadNote; repeated here so that this module
// stays import-free).
export type ReadNote = {
  address: string | null;
  index: { cycle: string | null; from: string } | null;
  retried: boolean;
};

// The first thing to do about a status line, the report's second line.
export const STATUS_LINE_FIRST_STEP = "First step: open the page; run `make check-prepared`.";

// Sentry keeps at most 200 characters of a tag's value.
export const TAG_MAX = 200;
// The longest rendering of a value that is not an Error, in a title and a tag.
export const VALUE_MAX = 60;

const cap = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

// A status line's title: Sentry titles the issue by the message's first line.
export function statusLineTitle(path: string, status: string): string {
  const answer = status === "network" ? "got no answer" : `answered ${status}`;
  return `Page could not load its data: ${path} ${answer}`;
}

// An index's age at `now` from its cycle (ISO time): "35 min", "7 h", "4 d 18 h"; null when
// the cycle is absent or not a time.
export function indexAge(cycle: string | null, now: number): string | null {
  const at = cycle === null ? NaN : Date.parse(cycle);
  if (Number.isNaN(at)) return null;
  const min = Math.max(0, Math.floor((now - at) / 60_000));
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60);
  return h < 24 ? `${h} h` : `${Math.floor(h / 24)} d ${h % 24} h`;
}

// A status line's tags beyond its subject and status: what the read asked for.
function readTags(read: ReadNote | undefined, now: number): { [tag: string]: string } {
  if (!read) return {};
  const tags: { [tag: string]: string } = { retried: read.retried ? "yes" : "no" };
  if (read.address) tags.address = cap(read.address, TAG_MAX);
  if (read.index) {
    tags.index_from = read.index.from;
    if (read.index.cycle) tags.index_cycle = cap(read.index.cycle, TAG_MAX);
    const age = indexAge(read.index.cycle, now);
    if (age) tags.index_age = age;
  }
  return tags;
}

// The keeper: inline in every page's head, before the early-read script. It keeps each
// `error` and `unhandledrejection` event as it came, with its kind, and does nothing else
// (the collector reads them later: uncaughtOf); it reads the list at each event, so a
// collector that has taken it over receives what comes later.
export function keeperScript(): string {
  return (
    `(function(w){var k=${JSON.stringify(ERRORS_GLOBAL)};w[k]=w[k]||[];` +
    "function p(t){w.addEventListener(t,function(e){w[k].push([t,e])})}" +
    'p("error");p("unhandledrejection")})(window)'
  );
}

// An uncaught thing as it is reported: an Error with its own stack trace, or a message
// titled by what arrived, with a fingerprint per kind (the report rule).
export type Uncaught =
  | { error: unknown }
  | { title: string; fingerprint: string[]; tags: { [tag: string]: string } };

const isError = (v: unknown) =>
  v instanceof Error || Object.prototype.toString.call(v) === "[object Error]";

// A value's type: `undefined`, `string`, `null`, or an object's tag (`Object`, `Event`).
function typeOf(v: unknown): string {
  if (v === null) return "null";
  if (typeof v !== "object" && typeof v !== "function") return typeof v;
  return Object.prototype.toString.call(v).slice(8, -1);
}

// Text that came from outside the page's own code, made fit to send: an address keeps no
// query string or fragment, an e-mail address is replaced, and it is capped.
function scrub(text: string, n: number): string {
  const s = text
    .replace(/\b([a-z][a-z0-9+.-]*:\/\/[^\s?#]*)[?#]\S*/gi, "$1")
    .replace(/[^\s@]+@[^\s@]+\.[a-z]{2,}/gi, "<e-mail>");
  return cap(s, n);
}

// A short rendering of a value that is not an Error. An object is described by its tag
// and a string `message` it holds, never by String(): an object with no prototype, or one
// whose toString throws, would throw here and lose every report after it.
function render(v: unknown): string {
  if (typeof v === "string") return scrub(JSON.stringify(v), VALUE_MAX);
  if (typeof v !== "object" || v === null) return typeof v === "symbol" ? "a symbol" : String(v);
  const message = (v as { message?: unknown }).message;
  const tag = typeOf(v);
  return typeof message === "string" ? scrub(`${tag}: ${message}`, VALUE_MAX) : tag;
}

type KeptEvent = {
  error?: unknown;
  message?: unknown;
  filename?: unknown;
  lineno?: unknown;
  colno?: unknown;
  reason?: unknown;
};

const isKept = (x: unknown): x is ["error" | "unhandledrejection", KeptEvent] =>
  Array.isArray(x) &&
  x.length === 2 &&
  (x[0] === "error" || x[0] === "unhandledrejection") &&
  typeof x[1] === "object" &&
  x[1] !== null;

// What the keeper kept (or a value pushed in its place), as it is reported. A real Error is
// sent with its own stack trace. Anything else is titled by what arrived:
//   - an `error` event whose message is the browser's "Script error." and that names no
//     file: a script of another origin, whose message and place the browser hides;
//   - an `error` event with no Error: its message, file, line and column;
//   - an `unhandledrejection` with no reason, or with one that is not an Error: its type and
//     a short rendering.
// Each kind has one fingerprint, so a kind stays one issue.
export function uncaughtOf(item: unknown): Uncaught {
  if (!isKept(item)) {
    if (isError(item)) return { error: item };
    const type = typeOf(item);
    return {
      title: `Uncaught value that is not an Error (${type}): ${render(item)}`,
      fingerprint: ["uncaught", "value", type],
      tags: { event: "unknown", value_type: type },
    };
  }
  const [kind, e] = item;
  if (kind === "unhandledrejection") {
    const reason = e.reason;
    if (isError(reason)) return { error: reason };
    const type = typeOf(reason);
    const tags: { [tag: string]: string } = { event: "unhandledrejection", value_type: type };
    if (reason === undefined) {
      return { title: "Unhandled rejection with no reason", fingerprint: ["uncaught", "rejection", type], tags };
    }
    tags.value = render(reason);
    return {
      title: cap(`Unhandled rejection whose reason is not an Error (${type}): ${tags.value}`, 99),
      fingerprint: ["uncaught", "rejection", type],
      tags,
    };
  }
  if (isError(e.error)) return { error: e.error };
  const message = typeof e.message === "string" ? e.message : "";
  const file = typeof e.filename === "string" ? scrub(e.filename, TAG_MAX) : "";
  if (/^Script error\.?$/.test(message) && !file) {
    return {
      title: "Script error from another origin: the browser hides its message and place",
      fingerprint: ["uncaught", "script-error-other-origin"],
      tags: { event: "error", value_type: typeOf(e.error) },
    };
  }
  const type = typeOf(e.error);
  const tags: { [tag: string]: string } = { event: "error", value_type: type };
  if (message) tags.message = scrub(message, TAG_MAX);
  if (file) tags.file = file;
  if (typeof e.lineno === "number" && e.lineno > 0) tags.line = String(e.lineno);
  if (typeof e.colno === "number" && e.colno > 0) tags.column = String(e.colno);
  const at = file ? ` (${file.split("/").pop()}${tags.line ? `:${tags.line}` : ""})` : "";
  return {
    title: cap(`Uncaught error event with no Error: ${scrub(message, VALUE_MAX) || "no message"}${at}`, 99),
    fingerprint: ["uncaught", "error-event", type],
    tags,
  };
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

// What is sent for a report of something uncaught or caught: the Error, or its message.
function formatted(r: Exclude<Report, { path: string }>): Uncaught {
  const u = uncaughtOf(r.error);
  if (r.kind !== "caught-error" || "error" in u) return u;
  return { ...u, title: u.title.replace(/^Uncaught value/, "Caught value") };
}

function fingerprintOf(r: Report): string[] {
  if ("path" in r) return ["status-line", r.path, r.status];
  const u = formatted(r);
  return "error" in u ? ["error", describe(u.error)] : u.fingerprint;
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
        tags: {
          part: "pages",
          kind: "status-line",
          subject: r.path,
          status: r.status,
          page: r.page,
          ...readTags(r.read, deps.now()),
        },
        fingerprint,
      });
      return;
    }
    const u = formatted(r);
    if ("error" in u) {
      // An error is titled by its own type and message, and keeps its own stack trace.
      sentry.captureException(u.error, { tags: { part: "pages", kind: r.kind, page: r.page } });
      return;
    }
    // Anything else is titled by what arrived (uncaughtOf), with no stack trace of its own.
    sentry.captureMessage(u.title, {
      level: "error",
      tags: { part: "pages", kind: r.kind, page: r.page, ...u.tags },
      fingerprint,
    });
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
    // `read`: what the failed read asked for (the reader's ReadNote), when known.
    reportStatusLine(path: string, httpStatus: number | null, read?: ReadNote): void {
      const status = httpStatus === null ? "network" : String(httpStatus);
      offer(read ? { path, status, page: pagePath(), read } : { path, status, page: pagePath() });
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

// A status line a page shows: kept until reports start, then sent (DataStatus calls it with
// the failed read's own result: its path, status and what it asked for).
export function reportStatusLine(path: string, httpStatus: number | null, read?: ReadNote): void {
  collector().reportStatusLine(path, httpStatus, read);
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
