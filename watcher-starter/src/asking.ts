// The asking tiers, as the grant runs them when no watcher runs (details, "Asking TBA").
//
// Which paths are due is a pure function of the calendar and the time each path was last
// asked. Each answer of status 200 is kept as the SHA-256 of its body, never read (the
// season's event list excepted, which the calendar is made from); a 304 to a conditional ask
// is no change; any other status, or no answer, is recorded for the source `starter` and
// changes nothing. A digest that differs from the one kept is a change, which starts the
// watcher with the path and its new digest.
//
// Paths are TBA's, relative to TBA_URL, as the backend writes them: `events/2027`,
// `event/2027casj/matches`, `event/2027casj/teams/simple`.
import { tierOf, type Event, type Tier } from "./calendar";
import type { Settings } from "./settings";

// What the grant keeps of each path it asks.
export type Kept = { asked_ms: number; etag: string | null; digest: string | null };

export type Ask = { path: string; conditional: boolean };

export type Answer =
  | { path: string; status: 200; digest: string; etag: string | null; body: ArrayBuffer }
  | { path: string; status: 304 }
  | { path: string; status: number; error?: string };

// TBA's own requests at once from one alarm: a Worker invocation keeps at most 6
// connections open (Cloudflare's limits).
export const ASK_AT_ONCE = 6;

function periodMs(tier: Tier, s: Settings): number | null {
  if (tier === "near") return s.cycleMs;
  if (tier === "mid") return s.midMs;
  if (tier === "far") return s.farMs;
  if (tier === "ended") return s.endedMs;
  return null;
}

// Every path due at the wall time `wallMs` (calendar time `calMs`): each live season's
// event list every cycle, conditionally; each event's matches (conditionally) and team list
// (without condition, since TBA's ETag for it stays the same while the list fills) at its
// tier's period; an ended event's matches only.
export function duePaths(
  seasons: Record<number, Event[]>,
  live: number[],
  calMs: number,
  wallMs: number,
  kept: Record<string, Kept>,
  s: Settings,
): Ask[] {
  const due = (path: string, period: number) => {
    const k = kept[path];
    return k === undefined || wallMs - k.asked_ms >= period;
  };
  const out: Ask[] = [];
  for (const year of live) {
    const list = `events/${year}`;
    if (due(list, s.cycleMs)) out.push({ path: list, conditional: true });
    for (const e of seasons[year] ?? []) {
      const tier = tierOf(e, calMs, s);
      const period = periodMs(tier, s);
      if (period === null) continue;
      const matches = `event/${e.key}/matches`;
      if (due(matches, period)) out.push({ path: matches, conditional: true });
      if (tier === "ended") continue;
      const teams = `event/${e.key}/teams/simple`;
      if (due(teams, period)) out.push({ path: teams, conditional: false });
    }
  }
  return out;
}

// Every path the asking can name for the live seasons: each season's event list, and each of
// its events' matches and team list. What the grant keeps of any other path is dropped.
export function pathsOf(seasons: Record<number, Event[]>, live: number[]): Set<string> {
  const out = new Set<string>();
  for (const year of live) {
    out.add(`events/${year}`);
    for (const e of seasons[year] ?? []) {
      out.add(`event/${e.key}/matches`);
      out.add(`event/${e.key}/teams/simple`);
    }
  }
  return out;
}

export async function sha256Hex(body: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", body);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// One ask of TBA. No answer at all is status 0 with its error, recorded by the caller.
export async function askOne(ask: Ask, kept: Kept | undefined, s: Settings): Promise<Answer> {
  const headers: Record<string, string> = { "X-TBA-Auth-Key": s.tbaKey };
  if (ask.conditional && kept?.etag) headers["If-None-Match"] = kept.etag;
  let res: Response;
  try {
    res = await fetch(s.tbaUrl + ask.path, { headers });
  } catch (err) {
    return { path: ask.path, status: 0, error: String(err) };
  }
  if (res.status === 304) return { path: ask.path, status: 304 };
  if (res.status !== 200) {
    await res.body?.cancel();
    return { path: ask.path, status: res.status };
  }
  const body = await res.arrayBuffer();
  return { path: ask.path, status: 200, digest: await sha256Hex(body), etag: res.headers.get("etag"), body };
}

// Every ask, at most ASK_AT_ONCE at a time, in order of the list.
export async function askAll(asks: Ask[], kept: Record<string, Kept>, s: Settings): Promise<Answer[]> {
  const out: Answer[] = new Array(asks.length);
  let next = 0;
  const lane = async () => {
    while (next < asks.length) {
      const i = next++;
      out[i] = await askOne(asks[i], kept[asks[i].path], s);
    }
  };
  await Promise.all(Array.from({ length: Math.min(ASK_AT_ONCE, asks.length) }, lane));
  return out;
}

// The paths whose digest changed, and the kept state after the answers.
export function absorb(answers: Answer[], kept: Record<string, Kept>, wallMs: number): Record<string, string> {
  const changed: Record<string, string> = {};
  for (const a of answers) {
    const before = kept[a.path];
    if (a.status === 200 && "digest" in a) {
      if (before?.digest !== a.digest) changed[a.path] = a.digest;
      kept[a.path] = { asked_ms: wallMs, etag: a.etag, digest: a.digest };
    } else {
      // A 304 changes nothing; any other status is asked again at its next period, and the
      // grant's record names it.
      kept[a.path] = { asked_ms: wallMs, etag: before?.etag ?? null, digest: before?.digest ?? null };
    }
  }
  return changed;
}

// The events of an event list's body, as the calendar keeps them.
export function eventsOf(body: ArrayBuffer, path: string): Event[] {
  const list = JSON.parse(new TextDecoder().decode(body)) as unknown;
  if (!Array.isArray(list)) throw new Error(`${path}: not a list of events`);
  return list.map((e: Record<string, unknown>) => {
    if (typeof e?.key !== "string") throw new Error(`${path}: an event without a key`);
    return { key: e.key, start_date: String(e.start_date), end_date: String(e.end_date) };
  });
}
