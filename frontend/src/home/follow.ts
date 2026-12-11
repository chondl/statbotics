// Followed events and teams, and the open or closed rows of the home page, kept in one
// localStorage key (contract 5.6). Import-free, erasable TypeScript: the storage object
// comes in as an argument, and every read and write is guarded, since blocked storage
// throws.

export const FOLLOW_KEY = "statbotics.follow.v1";

export type RowState = "open" | "closed";

export type FollowState = {
  v: 1;
  events: string[];
  teams: number[];
  rows: { [eventKey: string]: RowState };
};

type StorageLike = {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
};

export function emptyFollow(): FollowState {
  return { v: 1, events: [], teams: [], rows: {} };
}

function unique<T>(list: T[]): T[] {
  return list.filter((x, i) => list.indexOf(x) === i);
}

function clean(raw: unknown): FollowState {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return emptyFollow();
  const r = raw as { events?: unknown; teams?: unknown; rows?: unknown };
  const events = Array.isArray(r.events)
    ? unique(r.events.filter((e): e is string => typeof e === "string" && e.length > 0))
    : [];
  const teams = Array.isArray(r.teams)
    ? unique(r.teams.filter((t): t is number => typeof t === "number" && Number.isInteger(t) && t > 0))
    : [];
  const rows: { [k: string]: RowState } = {};
  if (r.rows && typeof r.rows === "object" && !Array.isArray(r.rows)) {
    for (const [k, v] of Object.entries(r.rows as { [k: string]: unknown })) {
      if (v === "open" || v === "closed") rows[k] = v;
    }
  }
  return { v: 1, events, teams, rows };
}

export function readFollow(storage: StorageLike | null): FollowState {
  if (!storage) return emptyFollow();
  try {
    const text = storage.getItem(FOLLOW_KEY);
    if (text === null) return emptyFollow();
    return clean(JSON.parse(text));
  } catch (e) {
    return emptyFollow();
  }
}

export function writeFollow(storage: StorageLike | null, state: FollowState): boolean {
  if (!storage) return false;
  try {
    storage.setItem(FOLLOW_KEY, JSON.stringify(state));
    return true;
  } catch (e) {
    return false;
  }
}

export function toggleEvent(state: FollowState, key: string): FollowState {
  const events = state.events.includes(key)
    ? state.events.filter((k) => k !== key)
    : state.events.concat([key]);
  return { ...state, events };
}

export function toggleTeam(state: FollowState, team: number): FollowState {
  const teams = state.teams.includes(team)
    ? state.teams.filter((t) => t !== team)
    : state.teams.concat([team]);
  return { ...state, teams };
}

export function setRow(state: FollowState, key: string, open: boolean): FollowState {
  return { ...state, rows: { ...state.rows, [key]: open ? "open" : "closed" } };
}

// The home page shows the current season only: an event key of another season can never
// be listed again, so it is dropped with its row state.
export function dropOtherSeasons(state: FollowState, currYear: number): FollowState {
  const prefix = String(currYear);
  const rows: { [k: string]: RowState } = {};
  for (const [k, v] of Object.entries(state.rows)) if (k.startsWith(prefix)) rows[k] = v;
  return { ...state, events: state.events.filter((k) => k.startsWith(prefix)), rows };
}
