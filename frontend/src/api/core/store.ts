// The fresh-or-settled read function (contract 4.4): every page read of a prepared file
// goes through it. Order: the in-memory memo, then the store (IndexedDB), then the
// network by the file's address. Nothing here awaits the index before the store.
// Erasable TypeScript; it imports only other import-free modules, by their .ts path, and
// takes the store, localStorage, the reader and the clock as arguments.
import type { Fetched } from "./fetched";
import type { UnsettledWindow } from "./freshness";
import type { Reader } from "./reader";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { FRESH_MS, currentUntil, eventWindow, isFresh, seasonWindows } from "./freshness.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { addressFor } from "./paths.ts";
import type { Address } from "./paths";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isFixedPath } from "./resolve.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { HINT_PREFIX } from "../earlyReads.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { yearFromPath } from "../yearFromPath.ts";

export const STORE_VERSION = "v7";
const OLD_PREFIX = "v6_";

// A file that must carry its windows and does not (F6.3): missing data. It is neither
// stored nor drawn, and a stored copy without them is never served.
export const LACKS_WINDOWS = "lacks-windows";
export type Windows = UnsettledWindow[] | null | typeof LACKS_WINDOWS;

// Where a file's unsettled windows come from (contract 2.3): the file holds them, or the
// caller supplies them (null: fresh; [] : settled), or the file is a season file, or the
// file is the companion of another (`of`: the companion of the file at `path`, judged by
// that file's windows). An `own` file with `companion` is read together with its companion
// file (an event file with its season's season figures file), by the companion reads
// (core/companions.ts), which the pages that read such files install (`installCompanions`).
export type Freshness<T> =
  | { kind: "own"; windows: (data: T) => Windows; companion?: true }
  | { kind: "given"; windows: UnsettledWindow[] | null }
  | { kind: "season" }
  | { kind: "of"; path: string };

// A settled file: no windows (contract 2.3, "every other file").
export const SETTLED: { kind: "given"; windows: UnsettledWindow[] } = { kind: "given", windows: [] };

// The windows a file holds in its `unsettled` field. A live season's season files, its
// season parts and the home files always carry it; without it the file lacks its windows.
export function ownWindows(data: unknown): UnsettledWindow[] | typeof LACKS_WINDOWS {
  const windows = (data as { unsettled?: UnsettledWindow[] | null } | null)?.unsettled;
  return Array.isArray(windows) ? windows : LACKS_WINDOWS;
}

// A file whose `unsettled` field gives its windows.
export const OWN_WINDOWS = { kind: "own" as const, windows: ownWindows };

// A season file, in every season: the season list `team_years/{year}`, its top-100 file,
// a team's season `team/{n}/{year}` and Noteworthy `noteworthy_matches/{year}`. While its
// season is live (the current season, or the index's trailing_year) the backend writes its
// windows into it (F6.3) and one without them is missing data. A past season's file
// carries none: read when the index names its season past, it is recorded settled
// (`unsettled: []`, `recordPast`), so a stored copy without windows is one this rule
// never kept and is read again.
export const SEASON_FILE: { kind: "season" } = { kind: "season" };

// An event file's own window; a missing or malformed date is fresh. It has a companion, its
// season's season figures file (core/seasonFiguresReads.ts).
export const eventFreshness: Freshness<{ event: { start_date?: string; end_date?: string } }> = {
  kind: "own",
  windows: (data) => {
    const w = eventWindow(data?.event?.start_date, data?.event?.end_date);
    return w ? [w] : null;
  },
  companion: true,
};

// A season's event list: the season windows of the events it holds (contract 2.2). It shows
// live state (event status, current week) while one of its events is unsettled; a past
// season's windows all lie behind now, so its list is settled.
export const seasonEventsFreshness: Freshness<{
  events?: { start_date?: string | null; end_date?: string | null }[];
}> = {
  kind: "own",
  windows: (data) => (Array.isArray(data?.events) ? seasonWindows(data.events) : LACKS_WINDOWS),
};

// The home listing: its own windows, and its `weeks`, which the writer gives it all season
// (leftover 5.4). A listing without them was written before they existed (a copy stored
// by an earlier build, still current by its windows) and is missing data, as a season's
// event list without its `events` is: never drawn or kept, read again.
export const homeListingFreshness: Freshness<{ weeks?: unknown; unsettled?: UnsettledWindow[] | null }> = {
  kind: "own",
  windows: (data) => (Array.isArray(data?.weeks) ? ownWindows(data) : LACKS_WINDOWS),
};

// A live list whose files hold no windows (Upcoming Matches): fresh, since no file the
// page holds says when the season's events are settled.
export const LIVE_LIST: { kind: "given"; windows: null } = { kind: "given", windows: null };

// The record kept in the store at `v7_${path}`. `address`: the URL the data was read from
// through the index (a versioned or epoch key, so it names the content); absent or null
// for a live copy or a fixed address. `digest`: an event file's (Fetched), absent for a
// copy an earlier build stored.
export type StoreRecord<T> = {
  data: T;
  fetchedAt: number;
  checkedAt: number;
  address?: string | null;
  digest?: string;
};

// A copy's data as a read's ok result, with its digest when it has one.
function okResult<T>(data: T, digest: string | undefined, storedAt?: number): Fetched<T> {
  const out: Fetched<T> = { status: "ok", data };
  if (storedAt !== undefined) out.storedAt = storedAt;
  if (digest !== undefined) out.digest = digest;
  return out;
}

export type KeyValueStore = {
  get(key: string): Promise<unknown>;
  set(key: string, value: unknown): Promise<void>;
  del(key: string): Promise<void>;
  keys(): Promise<string[]>;
};

export type HintStorage = {
  setItem(key: string, value: string): void;
};

export type StoreDeps = {
  reader: Pick<
    Reader,
    | "readWithAddress"
    | "resolve"
    | "readLive"
    | "readProbe"
    | "manifest"
    | "prefetch"
    | "readCurrent"
  >;
  store: KeyValueStore;
  // null when localStorage cannot be used; hints are then not written.
  hints: () => HintStorage | null;
  now: () => number;
  currYear: number;
  // Runs fn after the page's next idle moment.
  idle: (fn: () => void) => void;
  // Runs fn after ms (the head start and the silent bound); returns what cancels it.
  timer: (fn: () => void, ms: number) => (() => void) | undefined;
  // A page read past a store that had not answered within STORE_SILENT_MS: the page
  // collector reports it (reportStoreSilent).
  storeSilent: (s: StoreSilent) => void;
  // An error a read threw, which the read turns into its missing result: the page
  // collector reports it (reportCaughtError).
  readThrew: (e: unknown) => void;
  log?: (...args: unknown[]) => void;
};

// The race of the browser's store (IndexedDB) and the network (F15.3). A page read asks the
// store first; when the store has not answered within the file's head start
// (storeHeadStartMs), the network read starts too and the first usable answer wins. The
// head start covers a healthy store's read, so that a normal return visit sends no request
// a stored copy answers, and a store that never answers (another tab of the site holding a
// write on it, a store slow to open: the blank second load, Tue 12-15 18:20 PT) costs the
// page one head start. While one look at the store is past its head start unanswered, a new
// look starts the network read at once: the store's head starts of a page never add up.
//
// The head start is set by the kind of file the path names, so it is known before the store
// answers. Measured in Chromium with the production files (disk-backed profile, 36 reads of
// each file per CPU throttle) on a shared machine: Wed 12-16 07:25 PT, moderately loaded,
// and the season parts over 435 KB at Wed 12-16 08:18 PT, quiet:
// - STORE_HEAD_START_MS for every file but the large kinds below, the largest a season part
//   of 651 KB of JSON. On the loaded machine the files timed, at most 435 KB (teams/all, a
//   season's event list, the season part part=0, the top-100 file, the Records page's files
//   but teams_full, the home files), answered within 17 ms under a 4x CPU throttle. The
//   651 KB season part answered within 17.4 ms under 4x on the quiet machine, and a 690 KB
//   event file within 18.1 ms there, which passed 20 ms on 4 of 36 reads on the loaded
//   one: on a loaded machine the largest season parts may pass 20 ms too.
export const STORE_HEAD_START_MS = 20;
// - STORE_HEAD_START_LARGE_MS for an event file (0.7 MB of JSON typical, 1.3 MB for a
//   championship division), Noteworthy (1 MB) and the Records page's teams_full (2.2 to
//   3 MB): at most 74 ms under a 4x throttle.
export const STORE_HEAD_START_LARGE_MS = 100;
// - STORE_HEAD_START_SEASON_LIST_MS for the season list team_years/{year} (3.2 to 3.8 MB):
//   at most 114 ms under a 4x throttle.
export const STORE_HEAD_START_SEASON_LIST_MS = 150;

const LARGE_STORED = [/^event\//, /^noteworthy_matches\/\d{4}$/, /^records\/(\d{4}|all)\/teams_full$/];

// The head start of one look at the store, by the kind of file the path names.
export function storeHeadStartMs(path: string): number {
  if (/^team_years\/\d{4}$/.test(path)) return STORE_HEAD_START_SEASON_LIST_MS;
  return LARGE_STORED.some((re) => re.test(path)) ? STORE_HEAD_START_LARGE_MS : STORE_HEAD_START_MS;
}

// A store that has not answered within STORE_SILENT_MS is a silent store: a page read past it
// is reported (store-silent), so that a stuck store is seen though the visitor does not wait
// for it. A read whose network read failed waits for the store until then, since a stored
// copy would answer it; then it ends in the status line.
export const STORE_SILENT_MS = 2_000;

// A page read past a silent store: how it ended (the data, from the network, or the status
// line) and whether it was a page's own read or an intent read.
export type StoreSilent = {
  path: string;
  waitedMs: number;
  outcome: "data" | "status-line";
  read: "page" | "intent";
};

const LATE = Symbol("store-late");
const SILENT = Symbol("store-silent");

// One look at the store: its answer (the record, or null when it holds none or cannot be
// read), and two moments that come only while it has not answered: `late` at the head
// start, `silent` at STORE_SILENT_MS.
export type Look<T> = {
  record: Promise<StoreRecord<T> | null>;
  late: Promise<typeof LATE>;
  silent: Promise<typeof SILENT>;
};

// A network read's answer as the page uses it.
type NetAnswer<T> = { result: Fetched<T>; lacking: boolean; fetchedAt: number };

export type Answer = { result: Fetched<unknown>; fetchedAt: number };
// intent: started by an intent read.
export type MemoEntry = { promise: Promise<Answer>; done: Answer | null; intent: boolean };

// How one read goes; every field is the companion reads' (core/companions.ts). `co`: the
// read's companion. `at`: its address, by whether its file's copy is fresh (a companion is
// read where its file is). `now`: it reads the network at once and takes a stored copy only
// when that read fails (a companion read in its file's stage). `held`: whether its file's
// copy is fresh, for a read holding no copy of its own. `t`: the moment the read counts as
// made (a companion's is its file's, so both are current until the same moment). `look`: a
// look at the store started earlier (a companion's, started with its file's).
export type How = {
  co?: object | null;
  at?: (heldFresh: boolean | null | undefined, now: number) => Address;
  now?: boolean;
  held?: boolean | null;
  t?: number;
  look?: Look<unknown>;
};

// What the companion reads use of the store (makeStore's own functions).
export type StoreCore = {
  memo: Map<string, MemoEntry>;
  begin: <T>(path: string, freshness: Freshness<T>, intent: boolean, how: How) => MemoEntry;
  memoValid: <T>(entry: MemoEntry, freshness: Freshness<T>) => boolean;
  lookStore: <T>(path: string, as?: string) => Look<T>;
  readWith: <T>(path: string, freshness: Freshness<T>, intent: boolean, how: How) => Promise<Fetched<T>>;
  rehint: <T>(path: string, freshness: Freshness<T>) => void;
  now: () => number;
  currYear: number;
};

// The companion reads (core/companions.ts), as the store calls them: `start` when a read of
// a file with a companion begins, `net` when its network read starts at `address`, `drawn`
// when its stored copy is drawn with no request, `end` when its read has ended, and `read`
// for a read of the companion (`of`).
export type Companions = {
  start: (path: string, intent: boolean) => object;
  net: (co: object, address: Address, now: number) => void;
  drawn: <T>(co: object, path: string, freshness: Freshness<T>, data: T) => void;
  end: <T>(path: string, co: object, freshness: Freshness<T>, a: Answer) => void;
  read: <T>(path: string, of: string, intent: boolean) => Promise<Fetched<T>>;
};

export function windowsOf<T>(freshness: Freshness<T>, data: T): Windows {
  if (freshness.kind === "given") return freshness.windows;
  // A companion's (`of`) are its file's, which the companion reads give it as `given`.
  return freshness.kind === "season" ? ownWindows(data) : (freshness as { windows: (d: T) => Windows }).windows(data);
}

// The windows of a copy that has them (it was checked when read).
export function heldWindows<T>(freshness: Freshness<T>, data: T): UnsettledWindow[] | null {
  const windows = windowsOf(freshness, data);
  if (windows === LACKS_WINDOWS) throw new Error("a copy without its windows was kept");
  return windows;
}

export function makeStore(deps: StoreDeps) {
  const memo = new Map<string, MemoEntry>();
  const lastCheck = new Map<string, number>();
  let cleaned = false;
  const log = deps.log ?? (() => undefined);

  // What the data the page holds says of events it holds no copy of: a season's windows
  // (from its season parts, top-100 file, season list or home's files) and an event's own
  // window (from the season's event list). Learned from every copy the page uses.
  const seasonWins = new Map<number, UnsettledWindow[]>();
  // An event's own window; null: the event has no valid dates, so it is fresh (the rule).
  const eventWins = new Map<string, UnsettledWindow | null>();

  // The companion reads (core/companions.ts), once a page that reads a file with a companion
  // has installed them (installCompanions). A read of such a file before that is a defect in
  // the page's code: the read function throws, and the page's error is reported.
  let ext: Companions | null = null;
  function companions(): Companions {
    if (!ext) throw new Error("companion reads not installed");
    return ext;
  }

  function learn(path: string, data: unknown) {
    const season = /^team_years\/(\d{4})(\.|$)/.exec(path);
    const year = season ? Number(season[1]) : path.startsWith("home/") ? deps.currYear : null;
    if (year !== null) {
      // A past season's files hold no windows; they teach nothing.
      const windows = ownWindows(data);
      if (windows !== LACKS_WINDOWS) seasonWins.set(year, windows);
      learnPartEvents(data);
      return;
    }
    if (/^events\/\d{4}$/.test(path)) {
      const events = (data as { events?: unknown } | null)?.events;
      if (!Array.isArray(events)) return;
      for (const e of events) {
        const w = e && typeof e.key === "string" ? eventWindow(e.start_date, e.end_date) : null;
        if (w) eventWins.set(`event/${e.key}`, w);
      }
    }
  }

  // A season part's `event_windows`: the window of every event its rows name (contract
  // 3.1), computed by the backend's one rule. An event a row names that the map lacks has
  // no valid dates, so it is fresh. A part written before the field existed teaches only
  // its season windows. Every row of a season part carries `event_keys` (the writer's).
  function learnPartEvents(data: unknown) {
    const part = data as {
      event_windows?: unknown;
      team_years: { event_keys: string[] }[];
    } | null;
    const map = part?.event_windows;
    if (!part || !map || typeof map !== "object" || Array.isArray(map)) return;
    const windows = map as { [key: string]: unknown };
    for (const row of part.team_years) {
      for (const key of row.event_keys) {
        const w = windows[key];
        const ok = Array.isArray(w) && w.length === 2 && w.every((x) => typeof x === "number");
        eventWins.set(`event/${key}`, ok ? (w as UnsettledWindow) : null);
      }
    }
  }

  // What the data the page holds says of this event at now, as heldFresh would: true
  // unsettled, false settled, null nothing. Its own dates decide when the page holds them;
  // else its season's windows: none containing now means every event of the season is
  // settled, one containing now is taken as this event being unsettled (read at its live
  // copy only, so an unsettled event's file is transferred once; a settled one then costs
  // a 404 and a stage).
  function knownFresh(path: string, now: number): boolean | null {
    const m = /^event\/(\d{4})/.exec(path);
    if (!m) return null;
    if (eventWins.has(path)) {
      const own = eventWins.get(path);
      return own ? isFresh([own], now) : true;
    }
    const season = seasonWins.get(Number(m[1]));
    return season === undefined ? null : isFresh(season, now);
  }

  const storeKey = (path: string) => `${STORE_VERSION}_${path}`;

  // The store's record, or none when it holds none or cannot be read (F15.3: read as empty).
  async function getRecord<T>(path: string): Promise<StoreRecord<T> | null> {
    try {
      const rec = (await deps.store.get(storeKey(path))) as StoreRecord<T> | undefined;
      if (!rec || typeof rec !== "object" || !("data" in rec)) return null;
      return rec;
    } catch (e) {
      return null;
    }
  }

  // Looks at the store now past their head start and not yet answered.
  let slowLooks = 0;

  // One look at the store, with its head start (storeHeadStartMs) and silent bound; both
  // timers are cancelled when the store answers. While another look is past its head start
  // unanswered, this one's head start is already over (the head starts never add up).
  // `as`: the path whose head start the look takes (a companion's look takes its file's).
  function lookStore<T>(path: string, as?: string): Look<T> {
    let answered = false;
    let slow = false;
    let cancelLate: (() => void) | undefined;
    let cancelSilent: (() => void) | undefined;
    const late = new Promise<typeof LATE>((resolve) => {
      const over = () => {
        if (answered) return;
        slow = true;
        slowLooks += 1;
        resolve(LATE);
      };
      if (slowLooks > 0) over();
      else cancelLate = deps.timer(over, storeHeadStartMs(as || path));
    });
    const silent = new Promise<typeof SILENT>((resolve) => {
      cancelSilent = deps.timer(() => {
        if (answered) return;
        log(`The browser's store did not answer within ${STORE_SILENT_MS} ms: ${path}`);
        resolve(SILENT);
      }, STORE_SILENT_MS);
    });
    const record = getRecord<T>(path).then((rec) => {
      answered = true;
      if (slow) slowLooks -= 1;
      cancelLate?.();
      cancelSilent?.();
      return rec;
    });
    return { record, late, silent };
  }

  function writeHint(path: string, until: number) {
    try {
      deps.hints()?.setItem(`${HINT_PREFIX}${path}`, String(until));
    } catch (e) {
      // A full or blocked localStorage only costs a later early read.
    }
  }

  // Writes the record and the hint; neither is awaited by the reader of the data.
  function keep<T>(path: string, rec: StoreRecord<T>, freshness: Freshness<T>) {
    const at = deps.now();
    writeHint(path, currentUntil(heldWindows(freshness, rec.data), rec.checkedAt, at));
    let write: Promise<void>;
    try {
      write = deps.store.set(storeKey(path), rec);
    } catch (e) {
      return;
    }
    Promise.resolve(write).catch((e) => log("Error setting", e));
  }

  // At the first idle moment of a visit: every v6 entry is deleted, once.
  function cleanOldOnce() {
    if (cleaned) return;
    cleaned = true;
    deps.idle(async () => {
      try {
        const keys = await deps.store.keys();
        await Promise.all(
          keys.filter((k) => String(k).startsWith(OLD_PREFIX)).map((k) => deps.store.del(k))
        );
      } catch (e) {
        // Left for a later visit.
      }
    });
  }

  // One network read of a file by its address, with the URL it was read from when that
  // was through the index. A fixed address whose live read fails ends there: reading it
  // again without "no-cache" would take the browser's own, possibly old, copy as current.
  // An event the page holds no copy of is read as if held when the data the page holds
  // says what it is: settled through the index, unsettled at its live copy (knownFresh).
  // Only an event the page knows nothing of is probed.
  // `how.co`: the read's companion, started at the same address in the same tick as the
  // file's own request. `how.at`: a companion's address (How).
  async function network<T>(
    path: string,
    heldFresh: boolean | null | undefined,
    how: How
  ): Promise<{ result: Fetched<T>; address: string | null }> {
    try {
      const now = deps.now();
      const address = how.at
        ? how.at(heldFresh, now)
        : addressFor(path, deps.currYear, now, heldFresh ?? knownFresh(path, now));
      const own = readAt<T>(path, address);
      if (how.co) companions().net(how.co, address, now);
      return await own;
    } catch (e) {
      return { result: { status: "missing", path }, address: null };
    }
  }

  // The reader's read at a decided address (network turns a throw into its missing result).
  async function readAt<T>(path: string, address: Address): Promise<{ result: Fetched<T>; address: string | null }> {
    if (address === "index") return deps.reader.readWithAddress<T>(path);
    // The live copy and the index's file together: a probe adds a request, not a stage.
    if (address === "probe") return deps.reader.readProbe<T>(path);
    const live = await deps.reader.readLive<T>(path);
    if (live.status === "ok" || isFixedPath(path)) return { result: live, address: null };
    return deps.reader.readWithAddress<T>(path);
  }

  // A season file that answered without windows (SEASON_FILE): when the index names its
  // season past (neither the current season nor its trailing_year), it is recorded
  // settled. While its season is live, or when the index cannot be read to say, it stays
  // without them: missing data.
  async function recordPast<T>(path: string, freshness: Freshness<T>, data: T): Promise<T> {
    if (freshness.kind !== "season" || ownWindows(data) !== LACKS_WINDOWS) return data;
    const year = yearFromPath(path);
    if (year === null || year === deps.currYear) return data;
    const index = await deps.reader.manifest();
    if (!index || index.trailing_year === year) return data;
    return { ...data, unsettled: [] };
  }

  // The background check of a settled copy: at most once per minute per file; it writes
  // the store and the hint, never the memo. It waits for two idle moments: the first can
  // come between the answer and the page drawing it, and the check must not compete with
  // the draw. A copy read through the index whose address the index still gives holds the
  // same bytes: nothing is read and the record is not written, but the hint is, so that
  // a hint written under other windows (or before the copy settled) does not keep the head
  // script asking for an index the page does not use. Otherwise the file is read,
  // inflated and parsed once and written as is.
  function checkLater<T>(path: string, freshness: Freshness<T>, rec: StoreRecord<T>) {
    const t = deps.now();
    const last = lastCheck.get(path);
    if (last !== undefined && t - last < FRESH_MS) return;
    lastCheck.set(path, t);
    const check = async () => {
      if (rec.address && addressFor(path, deps.currYear, deps.now(), false) === "index") {
        if ((await deps.reader.resolve(path)) === rec.address) {
          const at = deps.now();
          writeHint(path, currentUntil(heldWindows(freshness, rec.data), at, at));
          return;
        }
      }
      const { result, address } = await network<T>(path, false, {});
      if (result.status !== "ok") return;
      const data = await recordPast(path, freshness, result.data);
      if (windowsOf(freshness, data) === LACKS_WINDOWS) return;
      const at = deps.now();
      const checked: StoreRecord<T> = { data, fetchedAt: at, checkedAt: at, address };
      if (result.digest !== undefined) checked.digest = result.digest;
      keep(path, checked, freshness);
    };
    deps.idle(() => deps.idle(check));
  }

  // A stored copy the read may use: one with the windows its file must carry.
  function usable<T>(freshness: Freshness<T>, stored: StoreRecord<T> | null): StoreRecord<T> | null {
    return stored && windowsOf(freshness, stored.data) !== LACKS_WINDOWS ? stored : null;
  }

  // A fresh copy inside its minute, or a settled copy checked after its data last settled.
  function isCurrent<T>(freshness: Freshness<T>, rec: StoreRecord<T>, t: number): boolean {
    return t < currentUntil(heldWindows(freshness, rec.data), rec.checkedAt, t);
  }

  // A current stored copy, drawn at once. `check`: a settled copy is then checked in the
  // background (not when a network read of the file is already on its way). `co`: with no
  // request for the file, its companion is read on its own, judged by the copy's windows.
  function drawStored<T>(
    path: string,
    freshness: Freshness<T>,
    rec: StoreRecord<T>,
    check: boolean,
    co?: object | null
  ): Answer {
    const t = deps.now();
    if (check && !isFresh(heldWindows(freshness, rec.data), t) && t - rec.checkedAt >= FRESH_MS) {
      checkLater(path, freshness, rec);
    }
    learn(path, rec.data);
    if (co) companions().drawn(co, path, freshness, rec.data);
    return { result: okResult(rec.data, rec.digest), fetchedAt: rec.checkedAt };
  }

  // The network read of a page read. A usable answer is learned from and kept (the store
  // record and the hint, not awaited), also when a stored copy has won the race meanwhile.
  async function fromNetwork<T>(
    path: string,
    freshness: Freshness<T>,
    heldFresh: boolean | null | undefined,
    how: How
  ): Promise<NetAnswer<T>> {
    const t = how.t || deps.now();
    const read = await network<T>(path, heldFresh, how);
    const answer: Fetched<T> =
      read.result.status === "ok"
        ? okResult(await recordPast(path, freshness, read.result.data), read.result.digest)
        : read.result;
    const lacking = answer.status === "ok" && windowsOf(freshness, answer.data) === LACKS_WINDOWS;
    // The file answered 200 without its windows: the status line reports that answer.
    const result: Fetched<T> = lacking ? { status: "missing", path, httpStatus: 200 } : answer;
    if (result.status === "ok") {
      learn(path, result.data);
      const rec: StoreRecord<T> = { data: result.data, fetchedAt: t, checkedAt: t, address: read.address };
      if (result.digest !== undefined) rec.digest = result.digest;
      keep(path, rec, freshness);
      lastCheck.set(path, t);
    }
    return { result, lacking, fetchedAt: t };
  }

  // The network's answer, or after a failed read the stored copy, served with its time
  // (D1: the page says it could not update, F10.1). A file without its windows is a defect
  // at the writer, never answered by an older copy.
  function settle<T>(path: string, net: NetAnswer<T>, rec: StoreRecord<T> | null): Answer {
    if (net.result.status !== "ok" && rec && !net.lacking) {
      log(`Served a stored copy after a failed read: ${path}`);
      return { result: okResult(rec.data, rec.digest, rec.fetchedAt), fetchedAt: rec.checkedAt };
    }
    return { result: net.result, fetchedAt: net.fetchedAt };
  }

  // A page read (F15.3): the store first; past its head start the network too, and the first
  // usable answer wins. The race changes when the network read starts, never which copy is
  // current: a stored copy is drawn only when the rule takes it as current.
  // `how.held`: a companion's file's freshness, for a read holding no copy (none: unknown).
  async function load<T>(path: string, freshness: Freshness<T>, look: Look<T>, how: How): Promise<Answer> {
    cleanOldOnce();
    const held = how.held;
    if (how.now) {
      // A companion read at its file's address: the network now; a stored copy only when
      // that read fails, as for any read (D1), until the store is silent.
      const net = await fromNetwork<T>(path, freshness, held, how);
      if (net.result.status === "ok") return settle(path, net, null);
      const stored = await Promise.race([look.record, look.silent]);
      return settle(path, net, stored === SILENT ? null : usable(freshness, stored));
    }
    const early = await Promise.race([look.record, look.late]);
    if (early !== LATE) {
      // The store answered inside its head start.
      const rec = usable(freshness, early);
      if (rec && isCurrent(freshness, rec, deps.now())) return drawStored(path, freshness, rec, true, how.co);
      const heldFresh = rec ? isFresh(heldWindows(freshness, rec.data), deps.now()) : held;
      return settle(path, await fromNetwork(path, freshness, heldFresh, how), rec);
    }
    // The store is late: the network read starts, judged by what the page has learned.
    const net = fromNetwork<T>(path, freshness, held, how);
    const first = await Promise.race([
      look.record.then((stored) => ({ stored })),
      net.then((answer) => ({ answer })),
    ]);
    if ("stored" in first) {
      const rec = usable(freshness, first.stored);
      if (rec && isCurrent(freshness, rec, deps.now())) return drawStored(path, freshness, rec, false);
      return settle(path, await net, rec);
    }
    if (first.answer.result.status === "ok") return settle(path, first.answer, null);
    // The network read failed: a stored copy would answer it, until the store is silent.
    const stored = await Promise.race([look.record, look.silent]);
    if (stored === SILENT) return settle(path, first.answer, null);
    const rec = usable(freshness, stored);
    if (rec && isCurrent(freshness, rec, deps.now())) return drawStored(path, freshness, rec, false);
    return settle(path, first.answer, rec);
  }

  // A page read past a silent store is reported once it has ended, with how it ended.
  function reportIfSilent(path: string, look: Look<unknown>, read: Promise<Answer>, intent: boolean) {
    void look.silent.then(() =>
      read.then((a) =>
        deps.storeSilent({
          path,
          waitedMs: STORE_SILENT_MS,
          outcome: a.result.status === "ok" ? "data" : "status-line",
          read: intent ? "intent" : "page",
        })
      )
    );
  }

  function memoValid<T>(entry: MemoEntry, freshness: Freshness<T>): boolean {
    if (!entry.done) return true; // in flight: shared
    const { result, fetchedAt } = entry.done;
    if (result.status !== "ok") return false;
    const t = deps.now();
    return t < currentUntil(heldWindows(freshness, result.data as T), fetchedAt, t);
  }

  // opts.intent: an intent read (core/intent.ts). A page read that shares an intent read
  // still in flight does not inherit its failure: when it fails, the page reads again at
  // once (the failed entry has left the memo by then), and only that read's failure is
  // the page's.
  function readFreshOrSettled<T>(
    path: string,
    freshness: Freshness<T>,
    opts?: { intent?: boolean }
  ): Promise<Fetched<T>> {
    if (freshness.kind === "of") return companions().read<T>(path, freshness.path, !!opts?.intent);
    return readWith(path, freshness, !!opts?.intent, {});
  }

  // A read by the memo, or a new one; `how.held` for a read with no copy of its own.
  function readWith<T>(path: string, freshness: Freshness<T>, intent: boolean, how: How): Promise<Fetched<T>> {
    const hit = memo.get(path);
    if (hit && memoValid(hit, freshness)) {
      if (hit.intent && !hit.done && !intent) {
        return hit.promise.then((a) =>
          a.result.status === "ok" ? (a.result as Fetched<T>) : readWith<T>(path, freshness, false, how)
        );
      }
      return hit.promise.then((a) => a.result as Fetched<T>);
    }
    const co = freshness.kind === "own" && freshness.companion ? companions().start(path, intent) : null;
    const entry = begin(path, freshness, intent, { ...how, co });
    if (co) void entry.promise.then((a) => companions().end(path, co, freshness, a));
    return entry.promise.then((a) => a.result as Fetched<T>);
  }

  // A new read, kept in the memo while it is current.
  function begin<T>(path: string, freshness: Freshness<T>, intent: boolean, how: How): MemoEntry {
    // A read that throws ends as a failed read does: missing, so the page shows its status
    // line (which reports it), and the error itself is reported (readThrew, the collector's
    // caught error). Left to reject, it left the page on "Loading" with neither.
    const look = (how.look as Look<T> | undefined) || lookStore<T>(path);
    const read = load(path, freshness, look, how).catch((e): Answer => {
      deps.readThrew(e);
      return { result: { status: "missing", path }, fetchedAt: deps.now() };
    });
    reportIfSilent(path, look, read, intent);
    const entry: MemoEntry = { promise: read, done: null, intent };
    memo.set(path, entry);
    entry.promise.then(
      (a) => {
        entry.done = a;
        if (a.result.status !== "ok" && memo.get(path) === entry) memo.delete(path);
      },
      () => {
        if (memo.get(path) === entry) memo.delete(path);
      }
    );
    return entry;
  }

  // The store's copy of a file, of any age, when the store answers inside its head start; else
  // none (the page reads on as though it held none). Not a page read: nothing is reported.
  async function peekStored<T>(path: string): Promise<{ data: T; fetchedAt: number } | null> {
    const look = lookStore<T>(path);
    const rec = await Promise.race([look.record, look.late]);
    return rec && rec !== LATE ? { data: rec.data, fetchedAt: rec.fetchedAt } : null;
  }

  function prefetchFile(path: string): Promise<void> {
    return deps.reader.prefetch(path).catch(() => undefined);
  }

  // A head start (the idle set): the file's bytes into the browser's cache by the byte-only
  // path, unless the page holds it as current: a memo entry it would use (or one in flight),
  // or a stored copy it would draw at once with no request. The idle set waits for the store
  // up to STORE_SILENT_MS, and a silent store loads nothing: the idle set must not turn a
  // slow store into a download of every file (the page that needs a file reads it). Not a
  // page read: nothing is reported. Nothing is parsed or stored: the page that needs the file
  // reads it by readFreshOrSettled with its own freshness.
  async function headStart<T>(path: string, freshness: Freshness<T>): Promise<void> {
    const hit = memo.get(path);
    if (hit && memoValid(hit, freshness)) return;
    const look = lookStore<T>(path);
    const stored = await Promise.race([look.record, look.silent]);
    if (stored === SILENT) return;
    const rec = usable(freshness, stored);
    if (rec && isCurrent(freshness, rec, deps.now())) return;
    return prefetchFile(path);
  }

  // Writes the hint of a file the page already holds in memory again, judged by windows
  // the page has learned since it read the file (team/{n} by its season part, which can
  // arrive after it). The record is not touched.
  function rehint<T>(path: string, freshness: Freshness<T>) {
    const done = memo.get(path)?.done;
    if (!done || done.result.status !== "ok") return;
    const windows = heldWindows(freshness, done.result.data as T);
    writeHint(path, currentUntil(windows, done.fetchedAt, deps.now()));
  }

  // The file as the data address gives it now: no memo, no stored copy, and no stored copy
  // served when the read fails. For a question about now that a copy of any age must not
  // answer (whether a team has a season, when its team-year file cannot be read). Nothing
  // is written: a record or hint kept under this read's terms could disagree with how the
  // file's own pages judge it.
  async function readNow<T>(path: string): Promise<Fetched<T>> {
    return (await network<T>(path, null, {})).result;
  }

  // Files as the index read now at an address no cache can hold names them
  // (reader.readCurrent; `unless` as there, null for a file not read): the page joins an
  // event file only with the season figures file naming its digest, and reads a matching
  // pair this way when the two it holds do not match (the season-file design's Choice 3).
  // Each file read is kept (the store record and the hint) and made the memo's copy, so the
  // page's later reads draw the matching pair. Not raced with the store: a stored copy is
  // what did not match.
  async function readCurrent(
    files: { path: string; freshness: Freshness<unknown>; unless?: string | null }[]
  ): Promise<(Fetched<unknown> | null)[]> {
    const t = deps.now();
    const reads = await deps.reader.readCurrent(
      files.map(({ path, unless }) => ({ path, unless }))
    );
    return reads.map((read, i) => {
      if (read === null) return null;
      const { path, freshness } = files[i];
      const result = read.result;
      if (result.status === "ok") {
        learn(path, result.data);
        const rec: StoreRecord<unknown> = {
          data: result.data,
          fetchedAt: t,
          checkedAt: t,
          address: read.address,
        };
        if (result.digest !== undefined) rec.digest = result.digest;
        keep(path, rec, freshness);
        lastCheck.set(path, t);
        const answer: Answer = { result, fetchedAt: t };
        memo.set(path, { promise: Promise.resolve(answer), done: answer, intent: false });
      }
      return result;
    });
  }

  // Installs the companion reads (core/companions.ts) once; `make` builds them over the
  // store's own functions.
  function installCompanions(make: (core: StoreCore) => Companions) {
    ext ??= make({ memo, begin, memoValid, lookStore, readWith, rehint, now: deps.now, currYear: deps.currYear });
  }

  return { readFreshOrSettled, peekStored, prefetchFile, headStart, rehint, readNow, readCurrent, installCompanions };
}

export type Store = ReturnType<typeof makeStore>;
