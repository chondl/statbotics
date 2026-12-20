// `make synthetic-catalogue`: the production profile's catalogue (the synthetic test
// document, "The catalogue"), made from the server's own address, read-only, one request at a
// time with the runner's pacing (after each answer twice its time, at least 0.25 s). Every
// entity is chosen by a rule from what the public routes answer; an entity no rule finds
// fails the run, naming it. A list's rows are counted with `limit=1` pages (its last row
// found by halving), so no list is read whole.
//
// What no route shows is not in it: a replayed match (the tables do not mark one).
import type { Catalogue, Scope, TableName } from "../../src/synthetic";

type Io = {
  fetch: (input: string, init?: RequestInit) => Promise<Response>;
  now: () => number;
  sleep: (ms: number) => Promise<void>;
  print: (line: string) => void;
};

type Row = Record<string, unknown>;

const USER_AGENT = "statbotics-synthetic-test/1";
const MIN_PAUSE_MS = 250;
const PAGE = 1000;
const SCOPE_MIN = 200;
const SCOPE_MAX = 400;
// A rule that checks candidates one at a time goes on to the end of their list: the entity
// it needs can be anywhere in it (production's offseason event with no playoffs is the 18th
// of 129), and stops at the first that qualifies.

class Server {
  requests = 0;
  constructor(private origin: string, private io: Io) {}

  async answer(path: string): Promise<{ status: number; body: unknown }> {
    const started = this.io.now();
    const r = await this.io.fetch(`${this.origin.replace(/\/$/, "")}${path}`, { headers: { "user-agent": USER_AGENT } });
    const text = await r.text();
    const ms = this.io.now() - started;
    this.requests += 1;
    await this.io.sleep(Math.max(MIN_PAUSE_MS, 2 * ms));
    if (r.status !== 200 && r.status !== 404) throw new Error(`synthetic-catalogue: ${path} answered ${r.status}: ${text.slice(0, 200)}`);
    return { status: r.status, body: r.status === 200 ? JSON.parse(text) : null };
  }

  async list(path: string): Promise<Row[]> {
    const got = await this.answer(path);
    if (got.status !== 200 || !Array.isArray(got.body)) throw new Error(`synthetic-catalogue: ${path} answered no list`);
    return got.body as Row[];
  }

  async all(path: string, query: string): Promise<Row[]> {
    const rows: Row[] = [];
    for (let offset = 0; ; offset += PAGE) {
      const page = await this.list(`${path}?${join(query, `limit=${PAGE}&offset=${offset}`)}`);
      rows.push(...page);
      if (page.length < PAGE) return rows;
    }
  }

  // A list's rows, counted by halving on `limit=1` pages.
  async count(path: string, query: string): Promise<number> {
    const has = async (offset: number) => (await this.list(`${path}?${join(query, `limit=1&offset=${offset}`)}`)).length > 0;
    if (!(await has(0))) return 0;
    let lo = 0;
    let hi = 1;
    while (await has(hi)) {
      lo = hi;
      hi *= 2;
    }
    while (hi - lo > 1) {
      const mid = Math.floor((lo + hi) / 2);
      if (await has(mid)) lo = mid;
      else hi = mid;
    }
    return lo + 1;
  }
}

const join = (...parts: string[]) => parts.filter((p) => p !== "").join("&");
const enc = encodeURIComponent;

function need<T>(value: T | undefined, what: string): T {
  if (value === undefined) throw new Error(`synthetic-catalogue: no ${what} found`);
  return value;
}

function counted(rows: Row[], field: string): [string, number][] {
  const counts = new Map<string, number>();
  for (const r of rows) {
    const v = r[field];
    if (typeof v === "string" && v !== "") counts.set(v, (counts.get(v) ?? 0) + 1);
  }
  return [...counts.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
}

const LIST: Record<TableName, string> = {
  year: "/v3/years",
  teams: "/v3/teams",
  team_years: "/v3/team_years",
  events: "/v3/events",
  team_events: "/v3/team_events",
  matches: "/v3/matches",
};

export async function makeCatalogue(origin: string, io: Io): Promise<Catalogue> {
  const s = new Server(origin, io);
  const years = (await s.all("/v3/years", "")).map((r) => r.year as number);
  const current = Math.max(...years);
  const previous = current - 1;
  const seasons = { first: Math.min(...years), shortened: 2020, absent: 2021, previous, current, next: current + 1 };

  const teams = await s.all("/v3/teams", "");
  const highest = Math.max(...teams.map((t) => t.team as number));
  const countries = counted(teams, "country");
  const states = counted(teams, "state");
  const districts = counted(teams, "district");
  const spaced = need(countries.map(([c]) => c).find((c) => c.includes(" ")), "country with a space in its name");

  let noEvents: number | undefined;
  for (const t of teams.filter((x) => x.active === false)) {
    if ((await s.answer(`/v3/team_year/${t.team}/${current}`)).status === 404) {
      noEvents = t.team as number;
      break;
    }
  }

  const events = await s.all("/v3/events", `year=${previous}`);
  const firstOf = (type: string) => need(events.find((e) => e.type === type)?.key as string | undefined, `${type} event of ${previous}`);
  const busiest = [...events].sort((a, b) => (b.num_teams as number) - (a.num_teams as number) || String(a.key).localeCompare(String(b.key)))[0];
  const israeli = need(events.find((e) => e.country === "Israel")?.key as string | undefined, `event in Israel in ${previous}`);
  const offseasons = events.filter((e) => e.type === "offseason").map((e) => e.key as string);
  let noPlayoffs: string | undefined;
  for (const e of offseasons) {
    if ((await s.list(`/v3/matches?event=${enc(e)}&elim=true&limit=1`)).length === 0 && (await s.list(`/v3/matches?event=${enc(e)}&limit=1`)).length > 0) {
      noPlayoffs = e;
      break;
    }
  }
  let noMatches: string | undefined;
  for (const e of await s.all("/v3/events", `year=${current}`)) {
    if ((await s.list(`/v3/matches?event=${enc(e.key as string)}&limit=1`)).length === 0) {
      noMatches = e.key as string;
      break;
    }
  }
  const named = {
    regional: firstOf("regional"),
    district: firstOf("district"),
    district_cmp: firstOf("district_cmp"),
    champs_div: firstOf("champs_div"),
    einstein: firstOf("einstein"),
    offseason: need(offseasons[0], `offseason event of ${previous}`),
    israeli,
    no_matches: need(noMatches, `event of ${current} with no matches`),
    no_playoffs: need(noPlayoffs, `offseason event of ${previous} with matches and no playoffs`),
    busiest: busiest.key as string,
  };

  const teamEvents: [number, string][] = [];
  for (const e of [...new Set(Object.values(named))]) {
    const first = (await s.list(`/v3/team_events?event=${enc(e)}&limit=1`))[0];
    if (first !== undefined) teamEvents.push([first.team as number, e]);
  }
  const israeliTeam = need(teamEvents.find(([, e]) => e === israeli)?.[0], "team at the event in Israel");

  // Teams at the offseason event with the highest numbers: one with no row in `teams` has a
  // letter in its key (a packed id); one whose every event is an offseason event is seen only
  // there.
  const lettered: number[] = [];
  let offseasonOnly: number | undefined;
  for (const e of offseasons) {
    for (const r of await s.list(`/v3/team_events?event=${enc(e)}&metric=team&limit=5`)) {
      const t = r.team as number;
      if (lettered.length < 2 && !lettered.includes(t) && (await s.answer(`/v3/team/${t}`)).status === 404) lettered.push(t);
      if (offseasonOnly === undefined) {
        const own = await s.list(`/v3/team_events?team=${t}&limit=${PAGE}`);
        if (own.length > 0 && own.every((x) => x.type === "offseason")) offseasonOnly = t;
      }
    }
    if (lettered.length >= 2 && offseasonOnly !== undefined) break;
  }
  const half = async (h: string) => need((await s.list(`/v3/team_years?year=${previous}&district=${h}&limit=1`))[0]?.team as number | undefined, `${h} team of ${previous}`);

  const matches: Record<string, string> = {};
  for (const m of await s.all("/v3/matches", `event=${enc(named.busiest)}`)) {
    const level = m.comp_level as string;
    if (matches[level] === undefined) matches[level] = m.key as string;
  }
  for (const y of years.filter((x) => x < previous).sort((a, b) => b - a)) {
    if (matches.qf !== undefined && matches.ef !== undefined) break;
    const div = (await s.list(`/v3/events?year=${y}&type=champs_div&limit=1`))[0];
    if (div === undefined) continue;
    for (const m of await s.list(`/v3/matches?event=${enc(div.key as string)}&elim=true&limit=${PAGE}`)) {
      const level = m.comp_level as string;
      if (matches[level] === undefined) matches[level] = m.key as string;
    }
  }
  const unplayed = (await s.list(`/v3/matches?year=${current}&limit=1`))[0];
  if (unplayed !== undefined) matches.unplayed = unplayed.key as string;

  const anchorEvent = need(events.find((e) => e.key === named.district), "the district event's row");
  const anchorTeam = need(teamEvents.find(([, e]) => e === named.district)?.[0], "team at the district event");
  const anchor = rowFilters(anchorTeam, anchorEvent, "false", "true");
  let apart: Record<string, string> | undefined;
  for (const y of years.filter((x) => x < previous).sort((a, b) => b - a)) {
    const other = (await s.list(`/v3/events?year=${y}&type=district_cmp&limit=${PAGE}`)).find(
      (e) => ROW_FILTERS.every((f) => e[f] !== null && e[f] !== undefined)
        && e.country !== anchorEvent.country && e.state !== anchorEvent.state && e.district !== anchorEvent.district,
    );
    if (other === undefined) continue;
    const team = (await s.list(`/v3/team_events?event=${enc(other.key as string)}&limit=1`))[0];
    if (team === undefined) continue;
    apart = rowFilters(team.team as number, other, "true", "false");
    break;
  }

  const stateCandidates = states.map(([st]) => `state=${enc(st)}`);
  const candidates: Record<TableName, string[]> = {
    team_years: [...stateCandidates.map((c) => `year=${previous}&${c}`), ...[...years].sort((a, b) => b - a).map((y) => `year=${y}`)],
    events: [`year=${previous}`, `year=${previous}&type=district`, `year=${previous}&type=regional`, `year=${previous}&country=USA`],
    team_events: [...stateCandidates.map((c) => `year=${previous}&${c}`), `year=${previous}`],
    matches: [...Array.from({ length: 9 }, (_, w) => `year=${previous}&week=${w}&elim=true`), `year=${previous}&elim=false`],
    teams: [...stateCandidates, ""],
    year: [""],
  };
  const tableRows = {} as Record<TableName, number>;
  const walkScopes = {} as Record<TableName, Scope>;
  for (const table of Object.keys(LIST) as TableName[]) {
    tableRows[table] = await s.count(LIST[table], "");
    if (tableRows[table] < SCOPE_MIN) {
      walkScopes[table] = { query: "", rows: tableRows[table] };
      continue;
    }
    let found: Scope | undefined;
    for (const query of candidates[table]) {
      const rows = await s.count(LIST[table], query);
      if (rows >= SCOPE_MIN && rows <= SCOPE_MAX) {
        found = { query, rows };
        break;
      }
    }
    walkScopes[table] = need(found, `walk scope of ${SCOPE_MIN} to ${SCOPE_MAX} rows for ${table}`);
  }
  const fewestDistrict = need(districts.at(-1)?.[0], "district");
  const districtScopes = {
    team_events: { query: "district=norcal", rows: await s.count("/v3/team_events", "district=norcal") },
    matches: { query: `district=${enc(fewestDistrict)}&year=${previous}`, rows: await s.count("/v3/matches", `district=${enc(fewestDistrict)}&year=${previous}`) },
  };
  const famous = 254;
  const teamScope = {
    team: famous,
    rows: {
      team_years: await s.count("/v3/team_years", `team=${famous}`),
      team_events: await s.count("/v3/team_events", `team=${famous}`),
      matches: await s.count("/v3/matches", `team=${famous}`),
    },
  };
  const bulk = { matches: await s.count("/v3/matches", `year=${previous}`), team_years: await s.count("/v3/team_years", `year=${previous}`) };
  const pick = (list: [string, number][], what: string): string[] => [need(list[0]?.[0], what), need(list.at(-1)?.[0], what)];

  io.print(`synthetic-catalogue: ${s.requests} requests to the server`);
  return {
    seasons,
    teams: {
      famous: [254, 1678],
      highest,
      no_events: need(noEvents, `team with no team year in ${current}`),
      offseason_only: need(offseasonOnly, "team seen only at offseason events"),
      lettered,
      israeli: israeliTeam,
      norcal: await half("norcal"),
      socal: await half("socal"),
    },
    events: named,
    team_events: teamEvents,
    matches,
    filters: { country: pick(countries, "country"), state: pick(states, "state"), district: pick(districts, "district"), spaced },
    districts: [...new Set(events.map((e) => e.district).filter((d): d is string => typeof d === "string"))].sort(),
    anchor,
    apart: need(apart, "district championship of an earlier season in another country"),
    walk_scopes: walkScopes,
    district_scopes: districtScopes,
    team_scope: teamScope,
    bulk,
    table_rows: tableRows,
  };
}

// The event fields a row-filter set names; an event that lacks one cannot give the set.
const ROW_FILTERS = ["year", "key", "country", "state", "district", "type", "week"] as const;

function rowFilters(team: number, event: Row, elim: string, active: string): Record<string, string> {
  const text = (v: unknown, what: string) => {
    if (v === null || v === undefined) throw new Error(`synthetic-catalogue: event ${String(event.key)} has no ${what}`);
    return String(v);
  };
  return {
    team: String(team),
    year: text(event.year, "year"),
    event: text(event.key, "key"),
    country: text(event.country, "country"),
    state: text(event.state, "state"),
    district: text(event.district, "district"),
    type: text(event.type, "type"),
    week: text(event.week, "week"),
    elim,
    active,
  };
}
