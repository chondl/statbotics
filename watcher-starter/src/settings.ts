// The starter's settings. Every one is required and has no default: a deploy that leaves
// one out, or gives one that does not parse, makes the grant refuse to run, naming it.
// Only CLOCK_PLAN may be unset or empty, which is production's value (the backend's rule,
// `backend/src/clock.py`); WITHOUT_PLAY and STARTER_REHEARSAL_TOKEN are required of a
// rehearsal starter and refused on any other.
import { parsePlan, type Plan } from "./clock";
import type { Grant } from "./grant";
import type { WatcherInstance } from "./instance";

export interface Env {
  GRANT: DurableObjectNamespace<Grant>;
  INSTANCE: DurableObjectNamespace<WatcherInstance>;
  // The private bucket, where the grant writes `watcher/calendar.json`.
  PRIVATE: R2Bucket;
  RELEASE_COMMIT: string;
  CURRENT_SEASON: string;
  TBA_URL: string;
  TBA_AUTH_KEY: string;
  // The data address whose fixed addresses the purge may name, and its zone.
  DATA_ADDRESS: string;
  ZONE_ID: string;
  PURGE_TOKEN: string;
  WATCHER_CYCLE_S: string;
  WATCHER_NEAR_DAYS: string;
  WATCHER_MID_DAYS: string;
  WATCHER_MID_S: string;
  WATCHER_FAR_S: string;
  WATCHER_ENDED_S: string;
  WATCHER_LEASE_S: string;
  // The container's size for the watcher and for the nightly pass: a named instance type or
  // {"vcpu", "memoryMib", "diskMb"} as JSON.
  WATCHER_INSTANCE_TYPE: string;
  NIGHTLY_INSTANCE_TYPE: string;
  // The names of the settings passed to every container at its start, comma-separated:
  // every setting `python3 -m src.settings --check watcher` names. Each must be a setting
  // or secret of this Worker.
  WATCHER_SETTING_NAMES: string;
  CLOCK_PLAN?: string;
  // The rehearsal's starter only, and required there; a production starter given either is
  // refused. WITHOUT_PLAY: the stretches of the calendar clock (the rehearsal clock) in which
  // the watcher does not run, so the starter asks the stand-in and starts the watcher on a
  // change, as JSON [["from", "to"], ...] in UTC, from the conductor's stopped stretch.
  // STARTER_REHEARSAL_TOKEN: a secret made by the rig, the bearer token of
  // `POST /rehearsal/restart`.
  WITHOUT_PLAY?: string;
  STARTER_REHEARSAL_TOKEN?: string;
  // Whether a live season's files carry the season-wide fields (`embedded`, production's value,
  // also when unset) or leave them out (`left_out`, the rehearsal's until the season-file
  // design's ship 3; backend/src/settings.py). Passed to each container, so WATCHER_SETTING_NAMES
  // must name it when it is set; `left_out` only on a rehearsal starter.
  SEASON_WIDE_FIELDS?: string;
}

export type Instance =
  | "lite"
  | "basic"
  | "standard-1"
  | "standard-2"
  | "standard-3"
  | "standard-4"
  | { vcpu: number; memoryMib: number; diskMb: number };

export type Settings = {
  release: string;
  currentSeason: number;
  tbaUrl: string;
  tbaKey: string;
  dataAddress: string;
  zoneId: string;
  purgeToken: string;
  cycleMs: number;
  nearDays: number;
  midDays: number;
  midMs: number;
  farMs: number;
  endedMs: number;
  leaseMs: number;
  watcherInstanceType: Instance;
  nightlyInstanceType: Instance;
  containerEnv: Record<string, string>;
  // The rehearsal's stretches without play (none in production) and its token (null in
  // production, where the path it opens is refused).
  withoutPlay: [number, number][];
  rehearsalToken: string | null;
  plan: Plan | null;
  seasonWideFields: SeasonWideFields;
};

export type SeasonWideFields = "embedded" | "left_out";
export const SEASON_WIDE_VALUES: readonly SeasonWideFields[] = ["embedded", "left_out"];

// The settings only a rehearsal starter holds, and must hold.
export const REHEARSAL_ONLY = ["WITHOUT_PLAY", "STARTER_REHEARSAL_TOKEN"] as const;
// The container's settings the grant gives each start itself, never from the Worker's own.
export const GRANT_SET = ["WATCHER_GRANT", "WATCHER_INSTANCE", "WATCHER_DATA_URL"];
// The settings that make a process of the backend a rehearsal's (backend/src/settings.py,
// REHEARSAL_SETTINGS): never passed to a production starter's containers.
export const REHEARSAL_PROCESS = ["CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL"] as const;

// The data addresses a starter may purge at: production's and the rehearsal's.
export const PRODUCTION_DATA_ADDRESS = "data-statbotics.popcornpenguins.com";
export const REHEARSAL_DATA_ADDRESS = "data-matchday-statbotics.popcornpenguins.com";
export const TBA_OWN_URL = "https://www.thebluealliance.com/api/v3/";

const TBA_URL = /^https?:\/\/[A-Za-z0-9.-]+(:[0-9]+)?\/(.+\/)?api\/v3\/$/;
const NAMED = ["lite", "basic", "standard-1", "standard-2", "standard-3", "standard-4"];

export class BadSetting extends Error {}

function text(env: Env, name: keyof Env): string {
  const value = (env as unknown as Record<string, unknown>)[name];
  if (typeof value !== "string" || value === "") throw new BadSetting(`the setting ${name} is not set`);
  return value;
}

function positive(env: Env, name: keyof Env): number {
  const raw = text(env, name);
  const n = Number(raw);
  if (!/^[0-9]+(\.[0-9]+)?$/.test(raw) || !(n > 0)) throw new BadSetting(`the setting ${name} is not a positive number: ${raw}`);
  return n;
}

const CUSTOM_MOST: Record<string, number> = { vcpu: 4, memoryMib: 12288, diskMb: 20000 };

function instance(env: Env, name: keyof Env): Instance {
  const raw = text(env, name);
  if (NAMED.includes(raw)) return raw as Instance;
  let v: unknown;
  try {
    v = JSON.parse(raw);
  } catch {
    throw new BadSetting(`the setting ${name} is neither an instance type nor JSON`);
  }
  const o = v as Record<string, unknown>;
  const ok =
    typeof v === "object" &&
    v !== null &&
    Object.keys(o).sort().join(",") === "diskMb,memoryMib,vcpu" &&
    Object.values(o).every((x) => typeof x === "number" && x > 0);
  if (!ok) throw new BadSetting(`the setting ${name} must be {"vcpu", "memoryMib", "diskMb"}`);
  // Cloudflare's custom instance types go up to 4 vCPU, 12 GiB and 20 GB of disk
  // (docs/superpowers/research/2026-12-16-server-on-cloudflare/platform-facts.md).
  for (const [key, most] of Object.entries(CUSTOM_MOST)) {
    if ((o[key] as number) > most) throw new BadSetting(`the setting ${name} asks ${key} ${o[key]}, more than ${most}`);
  }
  return o as Instance;
}

function stretches(env: Env): [number, number][] {
  const raw = text(env, "WITHOUT_PLAY");
  let v: unknown;
  try {
    v = JSON.parse(raw);
  } catch {
    throw new BadSetting("the setting WITHOUT_PLAY is not JSON");
  }
  if (!Array.isArray(v)) throw new BadSetting("the setting WITHOUT_PLAY is not a list");
  return v.map((pair: unknown, i: number) => {
    const ms = Array.isArray(pair) && pair.length === 2 ? pair.map((t) => (typeof t === "string" && t.endsWith("Z") ? Date.parse(t) : NaN)) : [];
    if (ms.length !== 2 || ms.some(Number.isNaN) || ms[1] <= ms[0]) {
      throw new BadSetting(`the setting WITHOUT_PLAY: stretch ${i} is not ["from", "to"] in UTC, in order`);
    }
    return [ms[0], ms[1]] as [number, number];
  });
}

function containerEnv(env: Env, rehearsal: boolean): Record<string, string> {
  const names = text(env, "WATCHER_SETTING_NAMES").split(",").map((n) => n.trim());
  const out: Record<string, string> = {};
  for (const name of names) {
    if (!/^[A-Z][A-Z0-9_]*$/.test(name)) throw new BadSetting(`WATCHER_SETTING_NAMES: ${JSON.stringify(name)} is not a setting's name`);
    // A container given any of these is a rehearsal process (backend/src/settings.py,
    // REHEARSAL_SETTINGS), whose guards refuse production's buckets: a production starter's
    // own season, TBA address and clock stay with it.
    if (!rehearsal && (REHEARSAL_PROCESS as readonly string[]).includes(name)) {
      throw new BadSetting(`WATCHER_SETTING_NAMES names ${name}, which would make a production container a rehearsal process`);
    }
    // The deploy token, held as the purge token, stays with the starter: the container asks
    // the starter to purge.
    if (name === "PURGE_TOKEN" || name === "STARTER_REHEARSAL_TOKEN") {
      throw new BadSetting(`WATCHER_SETTING_NAMES names ${name}, which no container holds`);
    }
    // The grant sets these itself at each start (grant.ts, containerEnvOf).
    if (GRANT_SET.includes(name)) throw new BadSetting(`WATCHER_SETTING_NAMES names ${name}, which the grant sets at each start`);
    const value = (env as unknown as Record<string, unknown>)[name];
    if (typeof value !== "string") throw new BadSetting(`the setting ${name}, which WATCHER_SETTING_NAMES names, is not set`);
    out[name] = value;
  }
  return out;
}

// SEASON_WIDE_FIELDS: one of its two values, `left_out` on a rehearsal starter only, and named in
// WATCHER_SETTING_NAMES whenever it is set, so the container writes as the starter was told.
function seasonWide(env: Env, rehearsal: boolean, containerEnv: Record<string, string>): SeasonWideFields {
  const value = env.SEASON_WIDE_FIELDS;
  if (value === undefined) return "embedded";
  if (!(SEASON_WIDE_VALUES as readonly string[]).includes(value)) {
    throw new BadSetting(`the setting SEASON_WIDE_FIELDS is not one of ${SEASON_WIDE_VALUES.join(", ")}: ${value}`);
  }
  if (value === "left_out" && !rehearsal) {
    throw new BadSetting("the setting SEASON_WIDE_FIELDS is left_out, which only a rehearsal starter may give");
  }
  if (containerEnv.SEASON_WIDE_FIELDS !== value) {
    throw new BadSetting("the setting SEASON_WIDE_FIELDS is set and WATCHER_SETTING_NAMES does not name it: no container would hold it");
  }
  return value as SeasonWideFields;
}

// The settings of `env`, or BadSetting naming the first fault.
export function settingsOf(env: Env): Settings {
  const season = text(env, "CURRENT_SEASON");
  if (!/^[0-9]{4}$/.test(season)) throw new BadSetting(`the setting CURRENT_SEASON is not a season: ${season}`);
  const tbaUrl = text(env, "TBA_URL");
  if (!TBA_URL.test(tbaUrl)) throw new BadSetting(`the setting TBA_URL is not an http or https address ending in /api/v3/`);
  const planText = env.CLOCK_PLAN;
  const plan = typeof planText === "string" && planText !== "" ? parsePlan(planText) : null;
  const dataAddress = text(env, "DATA_ADDRESS");
  if (dataAddress !== PRODUCTION_DATA_ADDRESS && dataAddress !== REHEARSAL_DATA_ADDRESS) {
    throw new BadSetting(`the setting DATA_ADDRESS is not a data address of the mirror: ${dataAddress}`);
  }
  // A rehearsal starter (a clock plan, or a TBA address that is not TBA's own: the backend's
  // rule for a rehearsal process) purges only the rehearsal's data address, and alone holds
  // the rehearsal's two settings: the stretches without play and the rehearsal token.
  const rehearsal = plan !== null || tbaUrl !== TBA_OWN_URL;
  if (rehearsal && dataAddress !== REHEARSAL_DATA_ADDRESS) {
    throw new BadSetting(`a rehearsal starter's DATA_ADDRESS must be ${REHEARSAL_DATA_ADDRESS}, not ${dataAddress}`);
  }
  for (const name of REHEARSAL_ONLY) {
    const given = (env as unknown as Record<string, unknown>)[name] !== undefined;
    if (!rehearsal && given) throw new BadSetting(`the setting ${name} is the rehearsal's; a production starter holds none`);
  }
  const midDays = positive(env, "WATCHER_MID_DAYS");
  const nearDays = positive(env, "WATCHER_NEAR_DAYS");
  if (midDays < nearDays) throw new BadSetting("the setting WATCHER_MID_DAYS is less than WATCHER_NEAR_DAYS");
  const passed = containerEnv(env, rehearsal);
  const seasonWideFields = seasonWide(env, rehearsal, passed);
  return {
    release: text(env, "RELEASE_COMMIT"),
    currentSeason: Number(season),
    tbaUrl,
    tbaKey: text(env, "TBA_AUTH_KEY"),
    dataAddress,
    zoneId: text(env, "ZONE_ID"),
    purgeToken: text(env, "PURGE_TOKEN"),
    cycleMs: positive(env, "WATCHER_CYCLE_S") * 1000,
    nearDays,
    midDays,
    midMs: positive(env, "WATCHER_MID_S") * 1000,
    farMs: positive(env, "WATCHER_FAR_S") * 1000,
    endedMs: positive(env, "WATCHER_ENDED_S") * 1000,
    leaseMs: positive(env, "WATCHER_LEASE_S") * 1000,
    watcherInstanceType: instance(env, "WATCHER_INSTANCE_TYPE"),
    nightlyInstanceType: instance(env, "NIGHTLY_INSTANCE_TYPE"),
    containerEnv: passed,
    withoutPlay: rehearsal ? stretches(env) : [],
    rehearsalToken: rehearsal ? text(env, "STARTER_REHEARSAL_TOKEN") : null,
    plan,
    seasonWideFields,
  };
}
