// The page collector (requirements F13.6): the only code that sends error reports from a
// page, to Sentry. It reports an error the page's code did not catch and every status line a
// page shows, with the prepared file's path and the answer's status, each an issue; and two
// notes, each a log line at level warn and no issue: a read that worked only through the
// index read again at a fresh address (a stale index the visitor did not see) and a page
// read past a browser store that did not answer.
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
// says"): a status line is titled `Page could not load its data: <kind of file> answered
// <status>` and grouped by kind of file and answer (the issue hygiene design,
// docs/superpowers/specs/2026-12-16-sentry-issue-hygiene-design.md). A crawler's page
// reports nothing (CRAWLER).
//
// Import-free, erasable TypeScript: Sentry's library and the build settings come in by
// dynamic import when reports start, so node --test loads this module and injects both.
import type * as SentryBrowser from "@sentry/browser";

export const KEEPER_MAX_BYTES = 400;
export const ERRORS_GLOBAL = "__statbotics_errors";
export const DRAW_KEY = "statbotics.errors.v1:draw";
export const SENT_KEY = "statbotics.errors.v1:sent";
export const REPORTS_PER_LOAD = 5;

type SentryLib = Pick<typeof SentryBrowser, "init" | "captureException" | "captureMessage" | "logger" | "flush">;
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
  // The browser's user agent (navigator.userAgent): read to tell a crawler (CRAWLER), never
  // sent.
  userAgent: () => string;
  // Tests only: Sentry's transport.
  transport?: unknown;
};

// What a page reports, with the page it was on when the report was made (the report rule:
// docs/superpowers/rig/deploy/DEPLOY.md, "What a report says").
type Report =
  | { error: unknown; kind: "uncaught-error" | "caught-error"; page: string }
  | { path: string; status: string; page: string; read?: ReadNote }
  | { recovered: RecoveredRead; kind: "stale-index-recovered"; page: string }
  | { silent: StoreSilent; kind: "store-silent"; page: string }
  | { mismatch: FiguresMismatch; kind: "season-figures-mismatch"; page: string };

// An event file and a season figures file of two publishes that a page read again to match
// (the season-file design's Choice 3), as the note's maker gives it with its log line's title
// and first step (core/seasonFigures.ts mismatchNote: the texts live with the event pages'
// code, not in the scripts every page loads). One line a browser a day, keyed whatever the
// file; MISMATCHES_KEY counts every pair the browser met since its last line, which the line
// carries as `mismatches`, so the lines give how often visitors waited, not only how many
// browsers did.
export type FiguresMismatch = {
  path: string;
  waitedMs: number;
  reread: "season-figures" | "both";
  outcome: "data" | "status-line";
  read: "page" | "intent";
  title: string;
  firstStep: string;
};
export const MISMATCHES_KEY = "statbotics.errors.v1:figures-mismatches";

// A page read past a browser store that had not answered within STORE_SILENT_MS, and how the
// read ended (core/store.ts StoreSilent, repeated here).
export type StoreSilent = {
  path: string;
  waitedMs: number;
  outcome: "data" | "status-line";
  read: "page" | "intent";
};

// A silent store's log line and first step: the daily limit keys it by STORE_SILENT_FINGERPRINT
// whatever the file (one a browser a day).
export function storeSilentTitle(path: string): string {
  return `Page read past a browser store that did not answer: ${path}`;
}
export function storeSilentFirstStep(s: StoreSilent): string {
  const waited = `the store had not answered after ${s.waitedMs / 1000} s`;
  if (s.outcome === "status-line") {
    return `First step: the network read failed too, so the visitor saw the status line (its own report names the file); ${waited}.`;
  }
  return (
    `First step: the visitor saw the data, from the network; ${waited}. ` +
    "The count is of browsers a day, not of page loads: a growing count is more browsers whose store stops answering."
  );
}
export const STORE_SILENT_FINGERPRINT = ["store-silent"];

// What a failed read asked for (core/fetched.ts ReadNote; repeated here so that this module
// stays import-free).
export type ReadNote = {
  address: string | null;
  index: { cycle: string | null; from: string } | null;
  retried: boolean;
};

// A read that worked only through the index read again at a fresh address (core/fetched.ts
// RecoveredRead, repeated here).
export type RecoveredRead = {
  path: string;
  stale: { cycle: string | null; from: string };
  staleAddress: string | null;
  fresh: { cycle: string | null; from: string };
  address: string;
};

// A recovered read's log line and first step. The daily limit keys it by RECOVERED_FINGERPRINT
// whatever the file (one a browser a day), so its count says whether stale indexes grow.
export function recoveredTitle(path: string): string {
  return `Page read through a stale index: ${path} recovered`;
}
export const RECOVERED_FIRST_STEP =
  "First step: find what served an index older than its files (index_age, index_from); the visitor saw the data.";
export const RECOVERED_FINGERPRINT = ["stale-index-recovered"];

// The first thing to do about a status line, the report's second line.
export const STATUS_LINE_FIRST_STEP = "First step: open the page; run `make check-prepared`.";

// Sentry keeps at most 200 characters of a tag's value.
export const TAG_MAX = 200;
// The longest rendering of a value that is not an Error, in a title and a tag.
export const VALUE_MAX = 60;

const cap = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

// The kind of file a prepared file's path names, for grouping: its first segment and "/…"
// (`event/2026laman` -> `event/…`, `team_years/2026.part=0` -> `team_years/…`), or the path
// itself when it has no "/". One kind of file and one answer is one issue: a cause such as a
// client holding an old index fails on many files of a kind at once, and the issue's tag
// `subject` names each file.
export function fileKind(path: string): string {
  const slash = path.indexOf("/");
  return slash < 0 ? path : `${path.slice(0, slash)}/…`;
}

// A status line's title: Sentry titles the issue by the message's first line, and the issue
// keeps the title of its latest event, so the title names the kind of file, not the file.
export function statusLineTitle(path: string, status: string): string {
  const answer = status === "network" ? "got no answer" : `answered ${status}`;
  return `Page could not load its data: ${fileKind(path)} ${answer}`;
}

// A crawler's user agent: one that names itself a bot, crawler, spider or slurp (bingbot,
// Googlebot, YandexBot, Yahoo! Slurp). Sentry's own crawler filter reads the user agent from
// the report's request headers, and a report carries none, so the collector does not start
// for a crawler: what its renderer meets (an index days old, seen Tue 12-15) is no
// visitor's. A phone of the brand CUBOT names itself so too, and is a visitor.
export const CRAWLER = /((?<!cu)bot|crawler|spider|slurp)\b/i;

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
  | { error: unknown; tags?: { [tag: string]: string } }
  | { title: string; fingerprint: string[]; tags: { [tag: string]: string } };

const isError = (v: unknown) =>
  v instanceof Error || Object.prototype.toString.call(v) === "[object Error]";

// A value's type: `undefined`, `string`, `null`, or an object's tag (`Object`, `Event`).
function typeOf(v: unknown): string {
  if (v === null) return "null";
  if (typeof v !== "object" && typeof v !== "function") return typeof v;
  return Object.prototype.toString.call(v).slice(8, -1);
}

// The most of a text from outside that is read at all: a huge string is cut here, before
// any work on it, and the cut drops the last, partial word, so no half of an address or an
// e-mail address is kept unscrubbed.
export const READ_MAX = 1000;

function bounded(text: string): string {
  if (text.length <= READ_MAX) return text;
  const cut = text.slice(0, READ_MAX);
  return cut.slice(0, cut.search(/\S*$/));
}

// Text that came from outside the page's own code, made fit to send: an address keeps no
// query string or fragment, an e-mail address is replaced, and it is capped.
function scrub(text: string, n: number): string {
  const s = bounded(text)
    .replace(/\b([a-z][a-z0-9+.-]*:\/\/[^\s?#]*)[?#]\S*/gi, "$1")
    .replace(/[^\s@]+@[^\s@]+\.[a-z]{2,}/gi, "<e-mail>");
  return cap(s, n);
}

// A short rendering of a value that is not an Error. An object is described by its tag
// and a string `message` it holds, never by String() and never walked: an object with no
// prototype, or one whose toString throws, would throw here, and a circular or huge one
// would never end. What still throws (a getter, a Proxy's trap, a revoked Proxy) is caught
// once, by uncaughtOf.
function render(v: unknown): string {
  if (typeof v === "string") return scrub(JSON.stringify(bounded(v)), VALUE_MAX);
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
//
// Reading what arrived can throw: a getter that throws, a Proxy whose trap throws, a revoked
// Proxy. Such a value is reported as unreadable, naming the event's kind where it is known
// (`unreadable`), so it never throws out of the collector and is still heard.
export function uncaughtOf(item: unknown): Uncaught {
  let kind = "unknown";
  try {
    if (isKept(item)) kind = item[0];
    return readUncaught(item);
  } catch (unreadableValue) {
    return unreadable(kind);
  }
}

// The report of a value that throws when read: one issue per event kind.
export function unreadable(kind: string): Uncaught {
  return {
    title: `Uncaught value that could not be read (${kind})`,
    fingerprint: ["uncaught", "unreadable", kind],
    tags: { event: kind, value_type: "unreadable" },
  };
}

function readUncaught(item: unknown): Uncaught {
  if (!isKept(item)) {
    if (isError(item)) return readable(item);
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
    if (isError(reason)) return readable(reason);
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
  const file = typeof e.filename === "string" ? scrub(e.filename, TAG_MAX) : "";
  if (isError(e.error)) {
    // An Error with no stack of its own (an extension's, another realm's) is told apart by the
    // event's file and line.
    const at: { [tag: string]: string } = { event: "error" };
    if (file) at.file = file;
    if (typeof e.lineno === "number" && e.lineno > 0) at.line = String(e.lineno);
    if (typeof e.colno === "number" && e.colno > 0) at.column = String(e.colno);
    return { ...readable(e.error), tags: at };
  }
  const message = typeof e.message === "string" ? e.message : "";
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

// An Error is sent as itself only when what Sentry's library and the fingerprint read of it
// (its name, message and stack) can be read; reading them here throws to uncaughtOf
// otherwise.
function readable(error: unknown): Uncaught {
  describe(error);
  void (error as { stack?: unknown }).stack;
  return { error };
}

// What is sent for a report of something uncaught or caught: the Error, or its message.
function formatted(r: Extract<Report, { error: unknown }>): Uncaught {
  const u = uncaughtOf(r.error);
  if (r.kind !== "caught-error" || "error" in u) return u;
  return { ...u, title: u.title.replace(/^Uncaught value/, "Caught value") };
}

// `u`: an uncaught or caught report as formatted once (what arrived is read once per report).
function fingerprintOf(r: Report, u: Uncaught | null): string[] {
  if ("path" in r) return ["status-line", fileKind(r.path), r.status];
  if ("recovered" in r) return RECOVERED_FINGERPRINT;
  if ("silent" in r) return STORE_SILENT_FINGERPRINT;
  if ("mismatch" in r) return [r.kind];
  const v = u === null ? formatted(r) : u;
  return "error" in v ? ["error", describe(v.error)] : v.fingerprint;
}

// The framework's signal that a page's draw was superseded: Next.js's `doRender` rejects the
// draw in progress when another starts, with an Error marked `cancelled`. Its router takes
// that for no failure, but `hydrate` leaves the first draw's promise unawaited (next 13.5.5,
// client/index.js, its last line), so a visitor who goes on before the first draw ends makes
// it an unhandled rejection. The visitor sees the page they went to; nothing failed. Only
// this signal, by its mark and its message: any other error is reported.
export function supersededDraw(error: unknown): boolean {
  const e = error as { cancelled?: unknown; message?: unknown };
  return isError(error) && e.cancelled === true && e.message === "Cancel rendering route";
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

  // One report sent, alone: a report whose making throws (a value that throws when read the
  // second time, Sentry's library failing on it) cannot stop the reports after it or the
  // collector; in its place goes one report naming its kind, under the same limits.
  function send(r: Report) {
    try {
      deliver(r);
    } catch (unsendable) {
      const kind = "path" in r ? "status-line" : r.kind;
      // A report that could not be sent is itself one, at level error.
      const fingerprint = ["report", "unsendable", kind];
      if (sentry && allowed(fingerprint)) {
        sentry.captureMessage(`Report that could not be sent: ${kind}`, {
          level: "error",
          tags: { part: "pages", kind: "unsendable", report_kind: kind, page: r.page },
          fingerprint,
        });
      }
    }
  }

  function deliver(r: Report) {
    if (!sentry) return;
    const u = "error" in r ? formatted(r) : null;
    if (u !== null && "error" in u && supersededDraw(u.error)) return;
    const fingerprint = fingerprintOf(r, u);
    // Every pair of two publishes met is counted, sent or not; a line carries the count.
    let mismatches = 0;
    if ("mismatch" in r) {
      const stored = readStored(MISMATCHES_KEY);
      mismatches = (typeof stored === "number" && stored >= 0 ? stored : 0) + 1;
      writeStored(MISMATCHES_KEY, mismatches);
    }
    // The daily limit counts each file of a status line apart, though they share an issue.
    if (!allowed("path" in r ? ["status-line", r.path, r.status] : fingerprint)) return;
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
    // The two leading indicators (the issue hygiene design, "Notes from pages"): no failure
    // for the visitor, so neither is an issue, mails or stands in `make sentry-open`. Each
    // is a log line at level warn, like the server's notes, counted and read in the log
    // lines; it is sent at once (a visitor may leave before the library's idle wait), and
    // the read's own failure, if it failed, is its status line's report.
    if ("recovered" in r) {
      const x = r.recovered;
      const age = indexAge(x.stale.cycle, deps.now());
      const attributes: { [name: string]: string } = {
        part: "pages",
        kind: r.kind,
        subject: x.path,
        page: r.page,
        first_step: RECOVERED_FIRST_STEP,
        index_from: x.stale.from,
        fresh_address: cap(x.address, TAG_MAX),
      };
      if (x.stale.cycle) attributes.index_cycle = cap(x.stale.cycle, TAG_MAX);
      if (age) attributes.index_age = age;
      if (x.staleAddress) attributes.address = cap(x.staleAddress, TAG_MAX);
      if (x.fresh.cycle) attributes.fresh_cycle = cap(x.fresh.cycle, TAG_MAX);
      sentry.logger.warn(recoveredTitle(x.path), attributes);
      void sentry.flush();
      return;
    }
    if ("silent" in r) {
      const s = r.silent;
      sentry.logger.warn(storeSilentTitle(s.path), {
        part: "pages",
        kind: r.kind,
        subject: cap(s.path, TAG_MAX),
        page: r.page,
        first_step: storeSilentFirstStep(s),
        waited_ms: String(s.waitedMs),
        outcome: s.outcome,
        read: s.read,
      });
      void sentry.flush();
      return;
    }
    if ("mismatch" in r) {
      const m = r.mismatch;
      sentry.logger.warn(m.title, {
        part: "pages",
        kind: r.kind,
        subject: cap(m.path, TAG_MAX),
        page: r.page,
        first_step: m.firstStep,
        waited_ms: String(Math.round(m.waitedMs)),
        reread: m.reread,
        outcome: m.outcome,
        read: m.read,
        mismatches: String(mismatches),
      });
      writeStored(MISMATCHES_KEY, 0);
      void sentry.flush();
      return;
    }
    if (u === null) return;
    if ("error" in u) {
      // An error is titled by its own type and message, and keeps its own stack trace.
      sentry.captureException(u.error, { tags: { part: "pages", kind: r.kind, page: r.page, ...u.tags } });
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
    if (!settings.dsn || CRAWLER.test(deps.userAgent()) || !(browserDraw() < settings.share)) {
      // A local build, a crawler, or a browser outside the share: nothing is loaded or sent.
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
    // A read that worked only through the index read at a fresh address (the reader's
    // RecoveredRead): kept until reports start, then sent under the same limits.
    reportRecoveredRead(recovered: RecoveredRead): void {
      offer({ recovered, kind: "stale-index-recovered", page: pagePath() });
    },
    // A page read past a store silent for STORE_SILENT_MS: kept until reports start, then
    // sent under the same limits.
    reportStoreSilent(silent: StoreSilent): void {
      offer({ silent, kind: "store-silent", page: pagePath() });
    },
    // A pair of two publishes read again to match: kept until reports start, then sent
    // under the same limits, and counted (MISMATCHES_KEY) whether sent or not.
    reportFiguresMismatch(mismatch: FiguresMismatch): void {
      offer({ mismatch, kind: "season-figures-mismatch", page: pagePath() });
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
      userAgent: () => window.navigator.userAgent,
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

// A read that worked only through the index read at a fresh address: kept until reports
// start, then sent (the reader calls it, wired in storage.tsx).
export function reportRecoveredRead(recovered: RecoveredRead): void {
  collector().reportRecoveredRead(recovered);
}

// A page read past a store silent for STORE_SILENT_MS: kept until reports start, then sent
// (the store calls it, wired in storage.tsx).
export function reportStoreSilent(silent: StoreSilent): void {
  collector().reportStoreSilent(silent);
}

// A pair of two publishes an event or match page read again to match (core/seasonFigures.ts,
// wired in api/rejoin.ts): kept until reports start, then sent.
export function reportFiguresMismatch(mismatch: FiguresMismatch): void {
  collector().reportFiguresMismatch(mismatch);
}

// Called by _app.tsx once the page's content is drawn: loads Sentry's library and sends what
// was kept. A failure to load it stays an unhandled rejection in the console.
export function startErrorReports(): void {
  void collector().start();
}
