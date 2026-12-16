// The home page's rules: its state, which rows start open and in what order, and the
// text of a row, a card and the Updated line. Import-free, erasable TypeScript: type-only
// imports are erased, and `now`, the time zone and the being-played rule come in as
// arguments.
import type {
  HomeListing,
  HomeListingEvent,
  HomeLive,
  HomeLiveEvent,
  HomeMatchRow,
  HomeRankingRow,
  HomeWeek,
} from "../types/home";

export const MAX_OPEN = 4;
const MIN = 60;
// A gap to the next match this long reads as a break.
export const BREAK_SECONDS = 20 * MIN;
// No new result for this long while a match was due: the amber "No new results" line.
export const STALE_RESULTS_SECONDS = 20 * MIN;
// No successful check for this long: the amber "Not checked since" line.
export const STALE_CHECK_SECONDS = 15 * MIN;

// ---------- Dates ----------

const DAY_MS = 24 * 60 * 60 * 1000;
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

function dateMs(date: string): number {
  return Date.parse(`${date}T00:00:00Z`);
}

export function weekdayOf(date: string): string {
  return WEEKDAYS[new Date(dateMs(date)).getUTCDay()];
}

// "Sun 02-28"
export function shortDate(date: string): string {
  return `${weekdayOf(date)} ${date.slice(5)}`;
}

// The Monday of the Monday-to-Sunday week holding `date`.
export function weekMonday(date: string): string {
  const d = new Date(dateMs(date));
  const back = (d.getUTCDay() + 6) % 7;
  return new Date(d.getTime() - back * DAY_MS).toISOString().slice(0, 10);
}

export function daysBetween(from: string, to: string): number {
  return Math.round((dateMs(to) - dateMs(from)) / DAY_MS);
}

// The reader's calendar date; `timeZone` undefined means the reader's own.
export function readerDate(now: Date, timeZone?: string): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
}

// "10:33 AM", in the reader's clock (12-hour, as the site writes times).
export function clock(unixSeconds: number, timeZone?: string): string {
  return new Date(unixSeconds * 1000).toLocaleTimeString("en-US", {
    timeZone,
    hour: "numeric",
    minute: "2-digit",
  });
}

function dayOfUnix(unixSeconds: number, timeZone?: string): string {
  return readerDate(new Date(unixSeconds * 1000), timeZone);
}

// "Tue 8:00 AM"
export function dayClock(unixSeconds: number, timeZone?: string): string {
  return `${weekdayOf(dayOfUnix(unixSeconds, timeZone))} ${clock(unixSeconds, timeZone)}`;
}

// "47 min", "1 h 5 min"
export function duration(seconds: number): string {
  const m = Math.max(0, Math.floor(seconds / 60));
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h >= 24) {
    const d = Math.floor(h / 24);
    return d === 1 ? "1 day" : `${d} days`;
  }
  return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
}

// ---------- Page state ----------

export type PageState = "preseason" | "listed" | "nothing" | "season_over";

// Preseason runs until the Monday of the week of the season's first event; then the list
// of listed events, or the next event when nothing is listed, or the end of the season.
export function pageState(args: {
  firstStartDate: string | null;
  today: string;
  listedCount: number;
  nextCount: number;
}): PageState {
  const { firstStartDate, today, listedCount, nextCount } = args;
  if (firstStartDate && today < weekMonday(firstStartDate)) return "preseason";
  if (listedCount > 0) return "listed";
  if (nextCount > 0) return "nothing";
  return "season_over";
}

type IsListed = (
  e: { start_date: string; end_date: string; timezone?: string | null; year: number },
  now: Date,
  currYear: number
) => boolean;

export function listedKeys(
  listing: HomeListing,
  now: Date,
  currYear: number,
  isListed: IsListed
): string[] {
  return Object.keys(listing.events).filter((k) =>
    isListed({ ...listing.events[k], year: listing.year }, now, currYear)
  );
}

// ---------- Which rows start open, and the order ----------

export function distanceKm(a: [number, number], b: [number, number]): number {
  const r = Math.PI / 180;
  const dLat = (b[0] - a[0]) * r;
  const dLng = (b[1] - a[1]) * r;
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dLng / 2) ** 2;
  return 2 * 6371 * Math.asin(Math.sqrt(h));
}

// The distance test, shared by the home page and the Events order: how far an event is
// from the reader's place, in km; null when the place or the event's coordinates are not
// known.
export function kmFromPlace(
  place: { lat: number; lon: number } | null,
  e: { lat?: number | null; lng?: number | null }
): number | null {
  if (!place || typeof e.lat !== "number" || typeof e.lng !== "number") return null;
  return distanceKm([place.lat, place.lon], [e.lat, e.lng]);
}

// The registration test, shared by the home page and the Events order: whether a
// followed team is registered at an event, given the teams registered there.
export function followedTeamAt(teams: number[], followTeams: number[]): boolean {
  return teams.some((t) => followTeams.includes(t));
}

export type RowPlan = { order: string[]; open: string[]; pinned: string[] };

// Up to four rows start open: listed events a followed team is registered at, then
// followed events, then the events nearest the reader. Within each step, events being
// played come first. Followed rows past the fourth are pinned under the open ones; every
// other row follows in alphabetical order. Computed once per page load.
export function planRows(args: {
  keys: string[];
  events: { [key: string]: HomeListingEvent };
  followEvents: string[];
  followTeams: number[];
  place: { lat: number; lon: number } | null;
  now: Date;
  isBeingPlayed: (e: HomeListingEvent, now: Date) => boolean;
}): RowPlan {
  const { keys, events, followEvents, followTeams, place, now, isBeingPlayed } = args;
  const name = (k: string) => events[k].name;
  const byName = (a: string, b: string) => (name(a) < name(b) ? -1 : name(a) > name(b) ? 1 : 0);
  const playing: { [k: string]: boolean } = {};
  keys.forEach((k) => (playing[k] = isBeingPlayed(events[k], now)));
  const playedFirst = (cmp: (a: string, b: string) => number) => (a: string, b: string) =>
    playing[a] === playing[b] ? cmp(a, b) : playing[a] ? -1 : 1;

  const followed: string[] = [];
  const add = (list: string[]) => list.forEach((k) => followed.includes(k) || followed.push(k));
  add(
    keys
      .filter((k) => followedTeamAt(events[k].teams.map(([t]) => t), followTeams))
      .sort(playedFirst(byName))
  );
  add(keys.filter((k) => followEvents.includes(k)).sort(playedFirst(byName)));

  const open = followed.slice(0, MAX_OPEN);
  const pinned = followed.slice(MAX_OPEN);
  if (open.length < MAX_OPEN && place) {
    const km: { [k: string]: number } = {};
    keys.forEach((k) => {
      const d = kmFromPlace(place, events[k]);
      if (d !== null) km[k] = d;
    });
    keys
      .filter((k) => k in km && !followed.includes(k))
      .sort(playedFirst((a, b) => km[a] - km[b] || byName(a, b)))
      .slice(0, MAX_OPEN - open.length)
      .forEach((k) => open.push(k));
  }
  const rest = keys.filter((k) => !open.includes(k) && !pinned.includes(k)).sort(byName);
  return { order: open.concat(pinned, rest), open, pinned };
}

// A reader's own opening or closing of a row overrides the starting rule.
export function isRowOpen(key: string, plan: RowPlan, rows: { [k: string]: string }): boolean {
  if (rows[key] === "open") return true;
  if (rows[key] === "closed") return false;
  return plan.open.includes(key);
}

// ---------- Matches ----------

export function hasResult(m: HomeMatchRow): boolean {
  return m.red_score !== null && m.blue_score !== null && m.winner !== null;
}

function startOf(m: HomeMatchRow): number {
  return m.predicted_time ?? m.time;
}

// Recent matches: the last three with a result, newest first, and the matches played
// but not yet scored ("result not in yet"): no result, scheduled before the latest
// result, and fewer than three later results. Works on the live file's `recent` and on a
// whole event's matches alike.
export function selectRecent(matches: HomeMatchRow[]): {
  results: HomeMatchRow[];
  pending: HomeMatchRow[];
} {
  const done = matches.filter(hasResult).sort((a, b) => b.time - a.time);
  if (!done.length) return { results: [], pending: [] };
  const latest = done[0].time;
  const pending = matches
    .filter((m) => !hasResult(m) && m.time < latest)
    .filter((m) => done.filter((d) => d.time > m.time).length < 3)
    .sort((a, b) => b.time - a.time);
  return { results: done.slice(0, 3), pending };
}

export type ResultView = {
  name: string;
  side: "red" | "blue" | "tie";
  teams: number[];
  winScore: number;
  loseScore: number;
  correct: boolean | null;
};

// The latest result on one line: the winning alliance, the score with the winner's
// first, and whether the prediction was right (a tie counts as wrong, as on the site).
export function latestResult(recent: HomeMatchRow[]): ResultView | null {
  const m = recent.filter(hasResult).sort((a, b) => b.time - a.time)[0];
  if (!m) return null;
  const side = m.winner as "red" | "blue" | "tie";
  const blue = side === "blue";
  return {
    name: m.name,
    side,
    teams: blue ? m.blue : m.red,
    winScore: (blue ? m.blue_score : m.red_score) as number,
    loseScore: (blue ? m.red_score : m.blue_score) as number,
    correct: m.pred_winner ? m.pred_winner === m.winner : null,
  };
}

// ---------- Stage and next ----------

export function stageView(
  live: HomeLiveEvent | null,
  event: HomeListingEvent,
  today: string
): { text: string; pct: number | null } {
  const stage = live?.stage ?? "not_started";
  if (stage === "not_started") {
    if (event.start_date > today) return { text: `Starts ${weekdayOf(event.start_date)}`, pct: null };
    return { text: "Not started", pct: 0 };
  }
  if (stage === "quals") {
    const total = live.qual_total || 0;
    const pct = total ? Math.round((100 * live.qual_played) / total) : 0;
    return { text: total ? `Quals ${live.qual_played} of ${total}` : "Quals", pct };
  }
  if (stage === "selection") return { text: "Alliance selection", pct: 100 };
  if (stage === "playoffs") return { text: "Playoffs", pct: 100 };
  return { text: "Finished", pct: 100 };
}

// What is next: "Quals 52 at 10:33 AM", "Break, Quals 14 at 11:01 AM",
// "Break until Tue 8:00 AM", "Playoffs about 10:51 AM", "Schedule not posted yet".
export function nextView(
  live: HomeLiveEvent | null,
  nowSeconds: number,
  timeZone?: string
): { text: string; brk: boolean } | null {
  const stage = live?.stage ?? "not_started";
  if (stage === "finished") return null;
  const upcoming = (live?.upcoming ?? []).slice().sort((a, b) => startOf(a) - startOf(b));
  const m = upcoming[0];
  if (!m) {
    if (stage === "not_started") return { text: "Schedule not posted yet", brk: false };
    return null;
  }
  const t = startOf(m);
  const sameDay = dayOfUnix(t, timeZone) === dayOfUnix(nowSeconds, timeZone);
  if (stage === "selection") {
    return { text: `Playoffs about ${sameDay ? clock(t, timeZone) : dayClock(t, timeZone)}`, brk: false };
  }
  if (stage === "not_started") {
    return { text: `${m.name} ${sameDay ? "at " + clock(t, timeZone) : dayClock(t, timeZone)}`, brk: false };
  }
  if (!sameDay) return { text: `Break until ${dayClock(t, timeZone)}`, brk: true };
  if (t - nowSeconds >= BREAK_SECONDS) return { text: `Break, ${m.name} at ${clock(t, timeZone)}`, brk: true };
  return { text: `${m.name} at ${clock(t, timeZone)}`, brk: false };
}

// ---------- Top 8 ----------

export type TeamLine = {
  team: number;
  pos: number;
  rank: number | null;
  record: string | null;
  epa: number | null;
  followed: boolean;
};

export function top8View(
  live: HomeLiveEvent | null,
  followTeams: number[]
): { title: string; byRank: boolean; rows: TeamLine[]; extra: TeamLine[] } {
  const ranking: HomeRankingRow[] = live?.ranking ?? [];
  const byRank = ranking.some((r) => r[1] !== null);
  const lines: TeamLine[] = ranking.map((r, i) => ({
    team: r[0],
    pos: i + 1,
    rank: r[1],
    record: byRank && r[2] !== null ? `${r[2]}-${r[3] ?? 0}-${r[4] ?? 0}` : null,
    epa: r[5],
    followed: followTeams.includes(r[0]),
  }));
  const stage = live?.stage;
  const title = !byRank
    ? "Top 8 by EPA"
    : stage === "playoffs" || stage === "finished"
    ? "Top 8 after quals"
    : "Top 8 by rank";
  return {
    title,
    byRank,
    rows: lines.slice(0, 8),
    extra: lines.slice(8).filter((l) => l.followed),
  };
}

// ---------- The live file ----------

type Read<T> = { status: "ok"; data: T } | { status: "missing" | "not_found" };

// The live file that goes with the listing file. `failed` when it could not be read or is
// of another season: the page then shows the status line in place of the rows' live parts
// (spec item 16), never "Not started" for every event. Null while either is loading.
export function homeLive(
  listing: Read<HomeListing> | null,
  live: Read<HomeLive> | null
): { data: HomeLive | null; failed: boolean } {
  if (!listing || listing.status !== "ok" || !live) return { data: null, failed: false };
  if (live.status === "ok" && live.data.year === listing.data.year) return { data: live.data, failed: false };
  return { data: null, failed: true };
}

// The file the live parts' status line stands for, as it is reported (requirements F13.6):
// the failed read's path and the answer's status (null when none arrived), or, when the file
// was read but holds another season, its path with the answer's 200. Null when no status
// line shows. A failed read's line carries what it asked for (`read`, the reader's ReadNote).
export function liveStatusLine<R>(
  live:
    | { status: "ok" }
    | { status: "missing"; path: string; httpStatus?: number | null; read?: R }
    | { status: "not_found" }
    | null,
  failed: boolean
): { path: string; httpStatus: number | null; read?: R } | null {
  if (!failed || !live) return null;
  if (live.status === "missing") {
    const line = { path: live.path, httpStatus: live.httpStatus ?? null };
    return live.read === undefined ? line : { ...line, read: live.read };
  }
  return { path: HOME_LIVE_PATH, httpStatus: 200 };
}

export const HOME_LIVE_PATH = "home/live";

// The stamps of the Updated line. The states drawn from the live file (the list, and the
// card of the next event) take them from the live file only, so a page without its results
// shows no Updated line; preseason and the season's end show the listing file's.
export function updatedStamps(
  state: PageState | null,
  listing: HomeListing,
  live: { data: HomeLive | null }
): { changedAt: string | null; checkedAt: string | null } {
  if (state === "listed" || state === "nothing") {
    return { changedAt: live.data?.changed_at ?? null, checkedAt: live.data?.checked_at ?? null };
  }
  return { changedAt: live.data?.changed_at ?? listing.changed_at, checkedAt: live.data?.checked_at ?? null };
}

// ---------- The Updated line ----------

// True when a listed event being played has a match whose start has passed.
export function matchDue(
  live: HomeLive | null,
  keys: string[],
  nowSeconds: number
): boolean {
  if (!live) return false;
  return keys.some((k) => {
    const e = live.events[k];
    if (!e || e.stage === "finished" || e.stage === "not_started") return false;
    return e.upcoming.some((m) => startOf(m) <= nowSeconds);
  });
}

function isoSeconds(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  return isNaN(t) ? null : Math.floor(t / 1000);
}

export function updatedLine(args: {
  changedAt: string | null;
  checkedAt: string | null;
  nowSeconds: number;
  due: boolean;
  // Some listed event is being played, so the mirror is checking every few minutes.
  // Outside those hours the live file is not rewritten and the checks are not judged.
  active: boolean;
  timeZone?: string;
}): { tone: "green" | "amber"; text: string } | null {
  const { nowSeconds, due, active, timeZone } = args;
  const changed = isoSeconds(args.changedAt);
  const checked = isoSeconds(args.checkedAt);
  if (changed === null) return null;
  const at = (t: number) =>
    dayOfUnix(t, timeZone) === dayOfUnix(nowSeconds, timeZone) ? clock(t, timeZone) : dayClock(t, timeZone);
  if (active && checked !== null && nowSeconds - checked >= STALE_CHECK_SECONDS) {
    return { tone: "amber", text: `Not checked since ${at(checked)}. Results may be behind.` };
  }
  if (active && due && checked !== null && nowSeconds - changed >= STALE_RESULTS_SECONDS) {
    return {
      tone: "amber",
      text: `Checked ${duration(nowSeconds - checked)} ago. No new results for ${duration(nowSeconds - changed)}.`,
    };
  }
  return { tone: "green", text: `Updated ${at(changed)}, ${duration(nowSeconds - changed)} ago` };
}

// ---------- Small text helpers ----------

export function place(e: { city: string | null; state: string | null; country: string | null }): string {
  return [e.city, e.state, e.country].filter((x) => x).join(", ");
}

// Every number the home page draws from its two files goes through these: a value the
// file lacks or holds as null is drawn as a dash, never formatted (a null EPA once
// blanked the whole page).
export const DASH = "–";

function isNumber(n: unknown): n is number {
  return typeof n === "number" && Number.isFinite(n);
}

// "179.1" with one digit, "1412" with none.
export function numberText(n: number | null | undefined, digits: 0 | 1): string {
  if (!isNumber(n)) return DASH;
  return digits === 0 ? String(Math.round(n)) : n.toFixed(digits);
}

export function ordinal(n: number | null | undefined): string {
  if (!isNumber(n)) return DASH;
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th";
  return `${n}${s}`;
}

export function thousands(n: number | null | undefined): string {
  if (!isNumber(n)) return DASH;
  return String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

// "Sun 02-28 to Sat 03-06", or one day.
export function dateRange(first: string, last: string): string {
  return first === last ? shortDate(first) : `${shortDate(first)} to ${shortDate(last)}`;
}

const TYPE_NAMES: { [type: string]: [string, string] } = {
  regional: ["regional", "regionals"],
  district: ["district event", "district events"],
  district_cmp: ["district championship", "district championships"],
  offseason: ["offseason event", "offseason events"],
  invalid: ["other event", "other events"],
};

// The two championship event types, by the names the listing file gives them (the
// backend's EventType). The home page never counts them out: the Championship line and
// Week 8's "Championships" stand for them.
export const CHAMPIONSHIP_TYPES = ["champs_div", "einstein"];
const isChampionship = (type: string) => CHAMPIONSHIP_TYPES.includes(type);

// An event's kind on a card: "Regional", "District Championship", "Championship".
const TYPE_LABELS: { [type: string]: string } = {
  regional: "Regional",
  district: "District",
  district_cmp: "District Championship",
  champs_div: "Championship",
  einstein: "Championship",
  offseason: "Offseason",
};
export function eventTypeLabel(type: string): string | null {
  return TYPE_LABELS[type] ?? null;
}

// "61 regionals, 129 district events, 25 district championships, Championship"
export function typesText(byType: { [type: string]: number }): string {
  const parts: string[] = [];
  const order = ["regional", "district", "district_cmp"];
  const rest = Object.keys(byType).filter((t) => !order.includes(t) && !isChampionship(t));
  for (const t of order.concat(rest)) {
    const n = byType[t];
    if (!n) continue;
    const names = TYPE_NAMES[t] ?? TYPE_NAMES.invalid;
    parts.push(`${n} ${n === 1 ? names[0] : names[1]}`);
  }
  return parts.join(", ");
}

// The next event's "events that week" line in the nothing-listed card: "Week 1",
// "25 events, this one first". The count comes from the listing file's `weeks`, which it
// carries all season (leftover 5.4); null for an event with no week or a week not listed.
export function weekFact(
  e: { week: number | null; start_date: string },
  weeks: HomeWeek[]
): [string, string] | null {
  if (e.week === null || e.week === undefined) return null;
  const w = weeks.find((x) => x.week === e.week);
  if (!w || !isNumber(w.events)) return null;
  const count = `${thousands(w.events)} ${w.events === 1 ? "event" : "events"}`;
  return [`Week ${e.week}`, e.start_date === w.first_start ? `${count}, this one first` : count];
}

// "18 district, 7 regional" for one week, largest first.
export function weekTypesText(types: { [type: string]: number }): string {
  const short: { [t: string]: [string, string] } = {
    regional: ["regional", "regional"],
    district: ["district", "district"],
    district_cmp: ["district championship", "district championships"],
  };
  const keys = Object.keys(types).sort((a, b) => types[b] - types[a]);
  const parts = keys
    .filter((t) => !isChampionship(t) && types[t] > 0)
    .map(
      (t) => `${types[t]} ${(short[t] ?? TYPE_NAMES[t] ?? TYPE_NAMES.invalid)[types[t] === 1 ? 0 : 1]}`
    );
  if (keys.some((t) => isChampionship(t) && types[t] > 0)) parts.unshift("Championships");
  return parts.join(", ");
}

// Every country, in the file's order (most events first): "USA, Israel, Brazil, Mexico".
// The page limits the line to two lines.
export function countriesText(countries: string[]): string {
  return countries.join(", ");
}

// Last season's champions with their names: from the file's `names` (parallel to
// `teams`), else from the page's own lookup for a file written before the names.
export function championList(
  champions: { teams: number[]; names?: (string | null)[] | null },
  lookup: { [team: number]: string }
): { team: number; name: string }[] {
  return champions.teams.map((team, i) => ({
    team,
    name: champions.names?.[i] || lookup[team] || "",
  }));
}

// "USA 2,971 · Türkiye 257 · … · others 199"
export function teamsByCountryText(
  byCountry: { [c: string]: number | null },
  shown = 6
): string {
  const count = (n: number | null) => (isNumber(n) ? n : 0);
  const list = Object.entries(byCountry).sort((a, b) => count(b[1]) - count(a[1]));
  const head = list.slice(0, shown).map(([c, n]) => `${c} ${thousands(n)}`);
  const others = list.slice(shown).reduce((s, [, n]) => s + count(n), 0);
  return head.concat(others ? [`others ${thousands(others)}`] : []).join(" · ");
}
