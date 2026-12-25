// Turns the recorded prepared files (fixtures/recorded, see fixtures/README.md) into the
// fixture seasons of the page suite: the objects the fake data address serves, in six
// states.
//
// Seasons: 2027 current, with event 2027aaa unsettled at the test clock T0 and 2027bbb
// settled; 2026 trailing, with 2026ccc unsettled at T0 (T0 is before the trailing close
// instant); 2024 past. Team 254 is entered in both 2027 events. All three events are the
// recorded 2026casnv under new keys and dates.
//
// States:
//   A       every file at version A;
//   B       every file at version B (each differs from A in one marker value); the index
//           names the new versions and 2024 moves to a new year epoch; A's versioned and
//           hist objects stay served, as in the bucket;
//   closed  version A seen after the trailing close instant: the index holds 2026 as a
//           past season (hist/), and the live copies of events no longer unsettled at
//           T_CLOSED are gone;
//   before  version A seen at T_BEFORE, before 2027aaa and 2026ccc start: neither has a
//           live copy;
//   lagging version B with the live set of T_BEFORE: the index names B, but 2027aaa's
//           live copy still answers 404 (a copy not made yet, or a 404 kept at the edge);
//   collected version B after the blob collection: A's versioned objects are gone, so an
//           index of state A names files that answer 404;
//   figuresBehind, eventBehind
//           version B with one live copy a publish behind at the edge (A's): the current
//           season's season figures file, or 2027aaa's event file. Each season figures file
//           names its own state's event files' digests, so the live copies are of two
//           publishes (Choice 3).
//
// Each state exists under both values of the setting SEASON_WIDE_FIELDS (the season-file
// build's shared contract): by its own name with `embedded` (live seasons' event and team
// files carry the old fields) and as `${name}.left_out` (`stateName(name, "left_out")`),
// where the old fields are left out of live seasons' files as the contract's `left_out`
// section says. Under both, every season has its season figures file season_figures/{year}
// (versioned with a live copy while live, under hist/ once past) and each live season its
// 11 team figures parts team_figures/{year}.part={start} (versioned, no live copy). Each
// fixture team event's epa.norm is the value its season figures file's table gives, from
// the shared vectors (backend/tests/data/norm_epa_vectors.json, "fixture" cases), so the
// values a page joins equal the old fields.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { deflateSync, inflateSync } from "node:zlib";

import { TEAM_PART_STARTS, teamPartStart } from "../../src/api/core/teamParts.ts";

const require = createRequire(import.meta.url);

export const CURR = 2027;
export const TRAILING = 2026;
export const PAST = 2024;
export const HOUR = 3600 * 1000;
export const DAY = 24 * HOUR;

// The test clock. T0 is inside the windows of 2027aaa and 2026ccc and before the
// trailing close instant (Dec 28 2026 08:00 UTC); T_CLOSED is after it.
export const T0 = Date.UTC(2026, 11, 12, 20, 0);
export const TRAILING_CLOSE = Date.UTC(TRAILING, 11, 28, 8, 0);
export const T_CLOSED = Date.UTC(2026, 11, 28, 9, 0);
// One hour before the windows of 2027aaa and 2026ccc open (Dec 10 10:00 UTC).
export const T_BEFORE = Date.UTC(2026, 11, 10, 9, 0);

// Marker values: each file's two versions differ in exactly these.
export const MARK = { A: "Marker A", B: "Marker B" };
export const ROOKIES = { A: 4271, B: 5813 };
// A team with a past season and no team/{n} file.
export const GONE_TEAM = 6631;
// A team entered in the recorded 2024casj.
export const CASJ_TEAM = 6918;
// A listed team that has not played a match: its team/{n} holds no season.
export const NEW_TEAM = 19999;

const EPOCH = { A: 3, B: 4 };
const CLOSED_EPOCH_2026 = 3;
const HIST_EPOCH = 2;

const date = (ms) => new Date(ms).toISOString().slice(0, 10);
const T0_DAY = Date.UTC(2026, 11, 12);

// Event keys, the recorded event they are made from, and their dates.
export const EVENTS = {
  "2027aaa": { year: CURR, start: date(T0_DAY - DAY), end: date(T0_DAY + DAY) },
  "2027bbb": { year: CURR, start: date(T0_DAY - 22 * DAY), end: date(T0_DAY - 20 * DAY) },
  "2026ccc": { year: TRAILING, start: date(T0_DAY - DAY), end: date(T0_DAY + DAY) },
};
const SOURCE_EVENT = "2026casnv";

// --- the shared rule (interface 2.1, 2.2), checked against the shared vectors below ---

export function eventWindow(start, end) {
  const re = /^(\d{4})-(\d{2})-(\d{2})$/;
  const s = re.exec(start ?? "");
  const e = re.exec(end ?? "");
  if (!s || !e) return null;
  const from = Date.UTC(+s[1], +s[2] - 1, +s[3]) - 14 * HOUR;
  const until = Date.UTC(+e[1], +e[2] - 1, +e[3]) + (24 + 12 + 48) * HOUR;
  return [from, until];
}

export function seasonWindows(pairs) {
  const ws = pairs
    .map(([s, e]) => eventWindow(s, e))
    .filter(Boolean)
    .sort((a, b) => a[0] - b[0]);
  const out = [];
  for (const w of ws) {
    const last = out[out.length - 1];
    if (last && w[0] <= last[1]) last[1] = Math.max(last[1], w[1]);
    else out.push([...w]);
  }
  return out;
}

export const unsettledAt = (key, now) => {
  const w = eventWindow(EVENTS[key].start, EVENTS[key].end);
  return w[0] <= now && now < w[1];
};

function checkVectors() {
  const v = JSON.parse(
    readFileSync(
      new URL("../../../backend/tests/data/freshness_vectors.json", import.meta.url),
      "utf8"
    )
  );
  for (const c of v.event_windows) {
    const w = eventWindow(c.start_date, c.end_date);
    if (w[0] !== c.window[0] || w[1] !== c.window[1]) throw new Error("fixture event window rule");
  }
  for (const c of v.season_windows) {
    if (JSON.stringify(seasonWindows(c.events)) !== JSON.stringify(c.windows)) {
      throw new Error("fixture season window rule");
    }
  }
  if (v.trailing_close.find((t) => t.year === TRAILING).close_ms !== TRAILING_CLOSE) {
    throw new Error("fixture trailing close instant");
  }
}

// --- reading the recordings ---

const recorded = (name) =>
  JSON.parse(
    inflateSync(readFileSync(new URL(`./fixtures/recorded/${name}.bin`, import.meta.url)))
  );

// --- the season-file contract: its two values, the old fields, the fixture tables ---

export const SEASON_WIDE_VALUES = ["embedded", "left_out"];
export const stateName = (name, value) => (value === "embedded" ? name : `${name}.${value}`);

const backendData = (name) =>
  JSON.parse(readFileSync(new URL(`../../../backend/tests/data/${name}`, import.meta.url), "utf8"));
const LEFT_OUT = backendData("season_file_shapes.json").left_out;
// The fixture cases of the shared vectors, by the recorded event they were made for: the
// table, and each team's value at its recorded epa.total_points.
const FIXTURE_NORMS = Object.fromEntries(
  backendData("norm_epa_vectors.json")
    .cases.filter((c) => c.kind === "fixture")
    .map((c) => [
      c.event,
      {
        table: c.table,
        byTeam: new Map(c.values.map(([epa, norm, at]) => [Number(at.split(":")[1]), { epa, norm }])),
      },
    ])
);

// Each team event's epa.norm as its season's table gives it (the recording's own value was
// computed from production's table, which the fixture's season figures file does not carry).
function joinableNorms(ev, source) {
  const { byTeam } = FIXTURE_NORMS[source];
  for (const te of ev.team_events) {
    const v = byTeam.get(te.team);
    if (!v || v.epa !== te.epa.total_points) throw new Error(`no fixture vector for ${source}:${te.team}`);
    te.epa.norm = v.norm;
  }
}

const dropKeys = (obj, keys) => Object.fromEntries(Object.entries(obj).filter(([k]) => !keys.includes(k)));

// An event file without the old fields (the contract's left_out.event).
function eventLeftOut(ev) {
  const epaKeys = LEFT_OUT.event.remove_in_each_team_event.map((k) => k.replace(/^epa\./, ""));
  return {
    ...dropKeys(ev, LEFT_OUT.event.remove),
    team_events: ev.team_events.map((te) => ({ ...te, epa: dropKeys(te.epa, epaKeys) })),
  };
}

// team/{team} without the old fields (the contract's left_out.team): the current season's
// row keeps only its listed keys; every other season's row is whole.
function teamLeftOut(team) {
  const keep = LEFT_OUT.team.current_season_row_keeps;
  return {
    ...team,
    team: dropKeys(team.team, LEFT_OUT.team.remove_in_team),
    team_years: team.team_years.map((row) =>
      row.year === CURR ? Object.fromEntries(keep.map((k) => [k, row[k]])) : row
    ),
  };
}

// The row team/{team} carries for a season, as a team figures part holds it.
function figuresRow(row) {
  const keys = [
    "year", "team", "norm_epa", "unitless_epa", "epa_rank", "epa_percentile",
    "country_epa_rank", "country_epa_percentile", "district_epa_rank", "district_epa_percentile",
    "state_epa_rank", "state_epa_percentile", "ca_half", "ca_half_epa_rank", "ca_half_epa_percentile",
  ];
  for (const k of keys) if (!(k in row)) throw new Error(`team ${row.team}'s ${row.year} row lacks ${k}`);
  return Object.fromEntries(keys.map((k) => [k, row[k]]));
}
const zip = (obj) => deflateSync(Buffer.from(JSON.stringify(obj)));
const hash12 = (bytes) => createHash("sha256").update(bytes).digest("hex").slice(0, 12);
const clone = (o) => JSON.parse(JSON.stringify(o));

function makeEvent(key, v) {
  const spec = EVENTS[key];
  const text = JSON.stringify(recorded(`event-${SOURCE_EVENT}`)).replaceAll(SOURCE_EVENT, key);
  const ev = JSON.parse(text);
  ev.event.year = spec.year;
  ev.event.start_date = spec.start;
  ev.event.end_date = spec.end;
  ev.event.time = Math.floor(Date.parse(`${spec.start}T00:00:00Z`) / 1000);
  ev.event.name = `${ev.event.name} ${MARK[v]}`;
  ev.year.year = spec.year;
  for (const m of ev.matches) m.year = spec.year;
  for (const te of ev.team_events) {
    te.year = spec.year;
    te.event_name = ev.event.name;
  }
  joinableNorms(ev, SOURCE_EVENT);
  markTeamEvent(ev, v);
  return ev;
}

// The event page shows the event's name cut short, so the marker also goes on a team's
// name in its table: team 254, or the first team when 254 is not entered.
function markTeamEvent(ev, v) {
  const te = ev.team_events.find((t) => t.team === 254) ?? ev.team_events[0];
  te.team_name = `${te.team_name} ${MARK[v]}`;
}

function markSeason(season, v) {
  const s = clone(season);
  for (const row of s.team_years) if (row.team === 254) row.name = `${row.name} ${MARK[v]}`;
  return s;
}

const byEpa = (rows) => [...rows].sort((a, b) => b.epa.total_points - a.epa.total_points);

// --- one version of every file, by logical path ---

// `value`: SEASON_WIDE_FIELDS; `closed`: 2026 is a past season (its files keep every field).
function filesAt(v, { value = "embedded", closed = false } = {}) {
  const files = {};
  const events = {};
  for (const key of Object.keys(EVENTS)) events[key] = makeEvent(key, v);
  for (const [key, ev] of Object.entries(events)) files[`event/${key}`] = ev;
  files[`event/2024casj`] = (() => {
    const ev = recorded("event-2024casj");
    ev.event.name = `${ev.event.name} ${MARK[v]}`;
    joinableNorms(ev, "2024casj");
    markTeamEvent(ev, v);
    return ev;
  })();
  // The season figures files: each season's `year` as its event files carry it, and the
  // table its events' epa.norm were computed from.
  const yearOf = { [CURR]: events["2027aaa"].year, [TRAILING]: events["2026ccc"].year, [PAST]: files["event/2024casj"].year };
  const tableOf = { [CURR]: SOURCE_EVENT, [TRAILING]: SOURCE_EVENT, [PAST]: "2024casj" };
  for (const year of [CURR, TRAILING, PAST]) {
    files[`season_figures/${year}`] = { year: clone(yearOf[year]), norm_epa: FIXTURE_NORMS[tableOf[year]].table };
  }

  const currEvents = Object.keys(EVENTS).filter((k) => EVENTS[k].year === CURR);
  const windows = seasonWindows(currEvents.map((k) => [EVENTS[k].start, EVENTS[k].end]));
  const eventKeysOf = (team) =>
    currEvents.filter((k) => events[k].team_events.some((te) => te.team === team)).sort();

  const season = markSeason(recorded("team-years-2027"), v);
  for (const row of season.team_years) row.year = CURR;
  files[`team_years/${CURR}`] = { ...season, unsettled: windows };
  files[`team_years/${CURR}.limit=100.metric=epa`] = {
    ...season,
    team_years: byEpa(season.team_years).slice(0, 100),
    unsettled: windows,
  };
  for (const start of TEAM_PART_STARTS) {
    const rows = season.team_years
      .filter((row) => teamPartStart(row.team) === start)
      .map((row) => ({ ...row, event_keys: eventKeysOf(row.team) }));
    // The window of every event the part's rows name (contract 3.1).
    const keys = [...new Set(rows.flatMap((row) => row.event_keys))].sort();
    files[`team_years/${CURR}.part=${start}`] = {
      year: season.year,
      start,
      team_years: rows,
      unsettled: windows,
      event_windows: Object.fromEntries(
        keys.map((k) => [k, eventWindow(EVENTS[k].start, EVENTS[k].end)])
      ),
    };
  }
  const teamToEvents = {};
  for (const row of season.team_years) {
    const keys = eventKeysOf(row.team);
    if (keys.length) teamToEvents[String(row.team)] = keys;
  }
  files["team_to_events"] = { teams: teamToEvents, unsettled: windows };

  const past = markSeason(recorded("team-years-2024"), v);
  files[`team_years/${PAST}`] = past;
  files[`team_years/${PAST}.limit=100.metric=epa`] = {
    ...past,
    team_years: byEpa(past.team_years).slice(0, 100),
  };

  const team = recorded("team-254");
  team.team.name = `${team.team.name} ${MARK[v]}`;
  files["team/254"] = team;
  const teamYear = recorded("team-254-2024");
  teamYear.team_year.name = `${teamYear.team_year.name} ${MARK[v]}`;
  files["team/254/2024"] = teamYear;
  // A team with a 2024 season and no current or trailing one: its team-year file, and no
  // team/{n}, which its past-season page must not need.
  const gone = clone(teamYear);
  gone.team = { ...gone.team, team: GONE_TEAM, name: `Gone Robotics ${MARK[v]}` };
  gone.team_year = { ...gone.team_year, team: GONE_TEAM, name: `Gone Robotics ${MARK[v]}` };
  files[`team/${GONE_TEAM}/2024`] = gone;
  // A listed team with no season yet: its team/{n} as the writer gives it before the
  // team's first season.
  files[`team/${NEW_TEAM}`] = {
    ...team,
    team: { ...team.team, team: NEW_TEAM, name: `New Robots ${MARK[v]}`, active: true },
    team_years: [],
  };
  // A team entered in 2024casj, whose 2024 page links to that event, as the event page
  // links to it (the intent read tests move between the two).
  const casj = files["event/2024casj"];
  const entry = casj.team_events.find((te) => te.team === CASJ_TEAM);
  if (!entry) throw new Error(`team ${CASJ_TEAM} is not entered in 2024casj`);
  const inCasj = (m) =>
    m.alliances.red.team_keys.includes(CASJ_TEAM) || m.alliances.blue.team_keys.includes(CASJ_TEAM);
  const casjTeamYear = clone(teamYear);
  casjTeamYear.team = { ...casjTeamYear.team, team: CASJ_TEAM, name: entry.team_name };
  casjTeamYear.team_year = { ...casjTeamYear.team_year, team: CASJ_TEAM, name: entry.team_name };
  casjTeamYear.team_events = [clone(entry)];
  casjTeamYear.matches = clone(casj.matches.filter(inCasj));
  casjTeamYear.team_matches = clone(casj.team_matches.filter((tm) => tm.team === CASJ_TEAM));
  files[`team/${CASJ_TEAM}/2024`] = casjTeamYear;

  // The current season's event list (the Events page): its two events, with no
  // coordinates known.
  files[`events/${CURR}`] = {
    year: { year: CURR },
    events: currEvents.map((k) => ({ ...events[k].event, lat: null, lng: null })),
  };

  // The trailing season's Events page: its event list (no coordinates, as every season but
  // the current one) and its two order files at fixed addresses, live at T0, so each
  // carries the windows of every event of the season. 2026ccc is placed in San Jose.
  const trailingEvents = Object.keys(EVENTS).filter((k) => EVENTS[k].year === TRAILING);
  const trailingWindows = seasonWindows(trailingEvents.map((k) => [EVENTS[k].start, EVENTS[k].end]));
  files[`events/${TRAILING}`] = {
    year: { year: TRAILING },
    events: trailingEvents.map((k) => events[k].event),
  };
  const trailingTeams = {};
  for (const k of trailingEvents) {
    for (const te of events[k].team_events) (trailingTeams[String(te.team)] ??= []).push(k);
  }
  files[`team_to_events/${TRAILING}`] = { teams: trailingTeams, unsettled: trailingWindows };
  files[`event_places/${TRAILING}`] = { places: { "2026ccc": [37.33, -121.89] }, unsettled: trailingWindows };

  files["teams/all"] = [
    ...recorded("teams-all").map((t) =>
      t.team === 254 ? { ...t, name: `${t.name} ${MARK[v]}` } : t
    ),
    // Listed (it has a team page), inactive, and its team/{n} is not in the bucket.
    { team: GONE_TEAM, name: `Gone Robotics ${MARK[v]}`, active: false },
    { team: NEW_TEAM, name: `New Robots ${MARK[v]}`, active: true },
  ];
  files["events/all"] = [
    ...Object.keys(EVENTS).map((key) => ({ key, name: events[key].event.name })),
    { key: "2024casj", name: files["event/2024casj"].event.name },
  ];

  const listing = recorded("home-listing");
  listing.preseason.counts.rookies = ROOKIES[v];
  listing.unsettled = windows;
  // The pipeline writes the season's weeks at the top level all season (leftover 5.4); the
  // recording predates that and holds them only in its preseason part.
  listing.weeks = listing.preseason.weeks;
  files["home/listing"] = listing;
  const live = recorded("home-live");
  live.checked_at = `2026-12-12T19:5${v === "A" ? 0 : 5}:00+00:00`;
  live.unsettled = windows;
  files["home/live"] = live;

  // The record files (the Records page), made-up data from tests/fixtures/records/, the
  // same in every version.
  for (const [path, name] of Object.entries(RECORD_FILES)) {
    files[path] = JSON.parse(
      readFileSync(new URL(`../fixtures/records/${name}.json`, import.meta.url), "utf8")
    );
  }

  // The team figures parts of each live season: every team with a team/{n} row of that
  // season, its row exactly as team/{n} carries it.
  const teamFiles = Object.entries(files).filter(([p]) => /^team\/\d+$/.test(p));
  for (const year of closed ? [CURR] : [CURR, TRAILING]) {
    for (const start of TEAM_PART_STARTS) {
      const teams = {};
      for (const [, t] of teamFiles.sort(([a], [b]) => Number(a.slice(5)) - Number(b.slice(5)))) {
        const row = t.team_years.find((r) => r.year === year);
        if (row && teamPartStart(row.team) === start) teams[String(row.team)] = figuresRow(row);
      }
      files[`team_figures/${year}.part=${start}`] = { year, start, teams };
    }
  }

  if (value === "left_out") {
    const live = (year) => year === CURR || (year === TRAILING && !closed);
    for (const [path, data] of Object.entries(files)) {
      if (path.startsWith("event/") && live(data.event.year)) files[path] = eventLeftOut(data);
      if (/^team\/\d+$/.test(path)) files[path] = teamLeftOut(data);
    }
  } else if (value !== "embedded") {
    throw new Error(`SEASON_WIDE_FIELDS has no value ${value}`);
  }
  return files;
}

export const RECORD_FILES = {
  "records/2026/holders": "records-2026-holders",
  "records/2026/matches": "records-2026-matches",
  "records/2026/teams": "records-2026-teams",
  "records/2026/teams_full": "records-2026-teams_full",
  "records/2026/regions": "records-2026-regions",
  "records/all/teams": "records-all-teams",
  "records/all/teams_full": "records-all-teams_full",
  "records/2027/holders": "records-2027-holders",
};

// --- icons: the recorded data-URI file, and a 2-cell sheet made from its two icons ---

async function iconObjects() {
  const sharp = require("sharp");
  const part = recorded(`icons-${CURR}-0`);
  const teams = Object.keys(part.teams).sort((a, b) => a - b);
  const size = 40;
  const cols = 32;
  const cells = await Promise.all(
    teams.map((t, i) =>
      sharp(Buffer.from(part.teams[t].icon.split(",")[1], "base64"))
        .resize(size, size)
        .png()
        .toBuffer()
        .then((input) => ({ input, left: (i % cols) * size, top: Math.floor(i / cols) * size }))
    )
  );
  const sheet = await sharp({
    create: {
      width: cols * size,
      height: size,
      channels: 4,
      background: { r: 0, g: 0, b: 0, alpha: 0 },
    },
  })
    .composite(cells)
    .webp({ lossless: true })
    .toBuffer();
  const out = {};
  for (const year of [PAST, TRAILING, CURR]) {
    const sheetKey = `icon_sheets/${year}/0.${hash12(sheet)}`;
    const index = { year, start: 0, size, cols, sheet: sheetKey, teams: {} };
    teams.forEach((t, i) => (index.teams[t] = [i, part.teams[t].white ? 1 : 0]));
    out[`icon_sheets/${year}/0.bin`] = { body: zip(index), kind: "sheetIndex" };
    out[`${sheetKey}.webp`] = { body: sheet, kind: "sheet" };
    out[`icons/${year}/0.bin`] = { body: zip({ ...part, year }), kind: "icons" };
  }
  return out;
}

// --- the objects of one state, by R2 key ---

function versioned(objects, path, body) {
  const key = `v2/${path}.${hash12(body)}`;
  objects[`${key}.bin`] = { body, kind: "versioned" };
  return key;
}

// `at`: the instant whose live set the state holds (T0 unless closed).
function stateObjects(v, { closed = false, at = null, value = "embedded" } = {}) {
  const files = filesAt(v, { value, closed });
  // Each live season's season figures file names the digest of each of its event files as
  // this state writes them (the backend's season_figures.event_digests; Choice 3: a page
  // joins only matching files); a past season's names none.
  for (const year of closed ? [CURR] : [CURR, TRAILING]) {
    const keys = Object.keys(files).filter((p) => p.startsWith(`event/${year}`)).sort();
    files[`season_figures/${year}`].event_digests = Object.fromEntries(
      keys.map((p) => [p.slice("event/".length), hash12(zip(files[p]))])
    );
  }
  const objects = {};
  const blobs = {};
  const histEpochs = { [String(PAST)]: EPOCH[v] };
  if (closed) histEpochs[String(TRAILING)] = CLOSED_EPOCH_2026;
  const now = at ?? (closed ? T_CLOSED : T0);

  const partBlobs = {};
  for (const [path, data] of Object.entries(files)) {
    const body = zip(data);
    if (/^(home|records|team_to_events|event_places)\//.test(path)) {
      objects[`${path}.bin`] = { body, kind: "fixed" };
      continue;
    }
    if (path.startsWith("team/") && !path.includes(`/${PAST}`)) {
      partBlobs[path] = versioned(objects, path, body);
      continue;
    }
    const m = /^(?:event\/|events\/|team_years\/|team\/\d+\/|season_figures\/|team_figures\/)(\d{4})/.exec(path);
    const year = m ? Number(m[1]) : null;
    const hist = year === PAST || (closed && year === TRAILING);
    if (hist) {
      objects[`hist/${histEpochs[String(year)]}/${path}.bin`] = { body, kind: "hist" };
      continue;
    }
    blobs[path] = versioned(objects, path, body);
    const live =
      path === `team_years/${CURR}.limit=100.metric=epa` ||
      path.startsWith(`team_years/${CURR}.part=`) ||
      path.startsWith("season_figures/") ||
      (path.startsWith("event/") && EVENTS[path.slice(6)] && unsettledAt(path.slice(6), now));
    if (live) objects[`live/${path}.bin`] = { body, kind: "live" };
  }

  const teamParts = {};
  for (const start of TEAM_PART_STARTS) {
    const end = TEAM_PART_STARTS[TEAM_PART_STARTS.indexOf(start) + 1] ?? null;
    const own = Object.fromEntries(
      Object.entries(partBlobs).filter(([p]) => teamPartStart(Number(p.split("/")[1])) === start)
    );
    teamParts[String(start)] = versioned(
      objects,
      `manifest/teams/${start}`,
      zip({ start, end, blobs: own })
    );
  }

  const index = {
    schema: 2,
    cycle: closed ? "2026-12-28T08:55:00+00:00" : `2026-12-12T19:5${v === "A" ? 0 : 5}:00+00:00`,
    hist_epoch: HIST_EPOCH,
    hist_epochs: histEpochs,
    trailing_year: closed ? null : TRAILING,
    // As the pipeline writes it: always present, no window open at the fixtures' clocks.
    trailing_windows: {},
    chain_pending: false,
    blobs,
    team_parts: teamParts,
  };
  objects["manifest.bin"] = { body: zip(index), kind: "index" };
  return { objects, index };
}

// State `now` with the live copy of `path` as state `then` holds it.
function behind(now, then, path) {
  const key = `live/${path}.bin`;
  if (!now.objects[key] || !then.objects[key]) throw new Error(`no live copy ${key} to hold behind`);
  return { ...now, objects: { ...now.objects, [key]: then.objects[key] } };
}

// Builds every state under both values of SEASON_WIDE_FIELDS. Returns { states: { A, B,
// closed, …, "A.left_out", … } } where each state is
// { objects: Map(R2 key -> { body, kind }), index }, and `keyOf(state, path)`, the R2 key
// (without ".bin") a logical path resolves to in that state.
export async function makeFixtures() {
  checkVectors();
  const icons = await iconObjects();
  const build = (own, older = {}) => ({
    objects: new Map(Object.entries({ ...older, ...icons, ...own.objects })),
    index: own.index,
  });
  const states = {};
  for (const value of SEASON_WIDE_VALUES) {
    const a = stateObjects("A", { value });
    const b = stateObjects("B", { value });
    const closed = stateObjects("A", { closed: true, value });
    const before = stateObjects("A", { at: T_BEFORE, value });
    const lagging = stateObjects("B", { at: T_BEFORE, value });
    // Older versioned and hist objects stay in the bucket; fixed, live and the index do not.
    const kept = Object.fromEntries(
      Object.entries(a.objects).filter(([, o]) => o.kind === "versioned" || o.kind === "hist")
    );
    Object.assign(states, {
      [stateName("A", value)]: build(a),
      [stateName("B", value)]: build(b, kept),
      [stateName("closed", value)]: build(closed, kept),
      [stateName("before", value)]: build(before),
      [stateName("lagging", value)]: build(lagging, kept),
      // B after the blob collection deleted A's versioned files.
      [stateName("collected", value)]: build(b),
      // B with one live copy at the edge a publish behind (Choice 3: the two live copies
      // expire on their own clocks): the current season's season figures file still A's, or
      // the unsettled event 2027aaa's still A's.
      [stateName("figuresBehind", value)]: build(behind(b, a, "season_figures/2027"), kept),
      [stateName("eventBehind", value)]: build(behind(b, a, "event/2027aaa"), kept),
    });
  }

  function keyOf(state, path) {
    const s = states[state];
    if (s.index.blobs[path]) return s.index.blobs[path];
    for (const partKey of Object.values(s.index.team_parts)) {
      const part = JSON.parse(inflateSync(s.objects.get(`${partKey}.bin`).body));
      if (part.blobs[path]) return part.blobs[path];
    }
    // The season: a trailing "/YYYY" (team/{n}/{year}, where n can have four digits), else
    // the first four digits (event/{year}{code}).
    const m = /\/(\d{4})$/.exec(path) ?? /(\d{4})/.exec(path);
    const epoch = s.index.hist_epochs[m?.[1]] ?? HIST_EPOCH;
    if (s.objects.has(`hist/${epoch}/${path}.bin`)) return `hist/${epoch}/${path}`;
    throw new Error(`fixture has no ${path} in state ${state}`);
  }
  function partKeyOf(state, start) {
    return states[state].index.team_parts[String(start)];
  }
  return { states, keyOf, partKeyOf };
}
