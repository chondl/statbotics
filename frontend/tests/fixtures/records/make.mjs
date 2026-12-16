// Writes the record files' fixtures beside this script: the record files of the
// Records interface (docs/superpowers/plans/2026-12-15-remaining-features-interfaces.md,
// section 2) for a made-up 2026, the 2027 holders file before any match (no breakdown yet),
// and one answer of the mirror's server to a filtered match board (section 3). Every value
// is made up; the shapes, names and units are the interface's. Run with
// `node tests/fixtures/records/make.mjs` from frontend/ after changing it.
import { writeFileSync } from "node:fs";

const OUT = new URL("./", import.meta.url);
const write = (name, obj) => writeFileSync(new URL(`${name}.json`, OUT), JSON.stringify(obj) + "\n");

const YEAR = 2026;
const r1 = (x) => Math.round(x * 10) / 10;
const r2 = (x) => Math.round(x * 100) / 100;

// A small deterministic sequence, so a rerun writes the same files.
let seed = 7;
const rand = () => {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  return seed / 2147483648;
};

// --- events ---
const EVENTS = [
  ["2026caaa", "Northland Regional", 1, "Redwood", "USA", "CA", "ca", "norcal"],
  ["2026cbbb", "Southland Regional", 2, "Palmdale", "USA", "CA", "ca", "socal"],
  ["2026miccc", "Lakeshore District Event", 1, "Harbor", "USA", "MI", "fim", null],
  ["2026middd", "Pinewood District Event", 2, "Ridge", "USA", "MI", "fim", null],
  ["2026onee", "Maple District Event", 3, "Brookton", "Canada", "ON", "ont", null],
  ["2026txff", "Prairie District Event", 3, "Mesa", "USA", "TX", "fit", null],
  ["2026nygg", "Hudson Regional", 4, "Riverton", "USA", "NY", null, null],
  ["2026trhh", "Bosphorus Regional", 4, "Kadikoy", "Türkiye", null, null, null],
  ["2026waii", "Cascade District Event", 5, "Fernwood", "USA", "WA", "pnw", null],
  ["2026mijj", "Lakes State Championship", 5, "Harbor", "USA", "MI", "fim", null],
  ["2026cakk", "Golden State Championship", 6, "Redwood", "USA", "CA", "ca", "norcal"],
  ["2026txll", "Lone Star Championship", 6, "Mesa", "USA", "TX", "fit", null],
  ["2026onmm", "Maple Provincial Championship", 6, "Brookton", "Canada", "ON", "ont", null],
  ["2026ncnn", "Piedmont District Event", 2, "Oakdale", "USA", "NC", "fnc", null],
  ["2026cfoo", "Harvest Offseason Classic", 9, "Redwood", "USA", "CA", null, null],
  ["2026mipp", "Autumn Offseason Rumble", 9, "Harbor", "USA", "MI", null, null],
];
const eventName = Object.fromEntries(EVENTS.map((e) => [e[0], e[1]]));

// --- teams: number, name, country, state, district, ca_half ---
const TEAMS = [
  [9101, "Gearfoxes", "USA", "CA", "ca", "norcal"],
  [9102, "Copper Kites", "USA", "CA", "ca", "socal"],
  [9103, "Lakeside Lynx", "USA", "MI", "fim", null],
  [9104, "Northern Lights Robotics", "Canada", "ON", "ont", null],
  [9105, "Mesa Mechanics", "USA", "TX", "fit", null],
  [9106, "Hudson Hammers", "USA", "NY", null, null],
  [9107, "Bosphorus Bolts", "Türkiye", null, null, null],
  [9108, "Cascade Coders", "USA", "WA", "pnw", null],
  [9109, "Piedmont Pistons", "USA", "NC", "fnc", null],
  [9110, "Redwood Rovers", "USA", "CA", "ca", "norcal"],
  [9111, "Palm Circuit", "USA", "CA", "ca", "socal"],
  [9112, "Harbor Hawks", "USA", "MI", "fim", null],
  [9113, "Brookton Builders", "Canada", "ON", "ont", null],
  [9114, "Prairie Sparks", "USA", "TX", "fit", null],
  [9115, "Riverton Rockets", "USA", "NY", null, null],
  [9116, "Kadikoy Kinetics", "Türkiye", null, null, null],
  [9117, "Fernwood Falcons", "USA", "WA", "pnw", null],
  [9118, "Oakdale Otters", "USA", "NC", "fnc", null],
  [9119, "Ridge Runners", "USA", "MI", "fim", null],
  [9120, "Sierra Sprockets", "USA", "CA", "ca", "norcal"],
  [9121, "Coastline Cyborgs", "USA", "CA", "ca", "socal"],
  [9122, "Great Lakes Gizmos", "USA", "MI", "fim", null],
  [9123, "Maple Machines", "Canada", "ON", "ont", null],
  [9124, "Lone Star Logic", "USA", "TX", "fit", null],
  [9125, "Empire Engineers", "USA", "NY", null, null],
  [9126, "Anatolia Automata", "Türkiye", null, null, null],
  [9127, "Evergreen Electrons", "USA", "WA", "pnw", null],
  [9128, "Tar Heel Titans", "USA", "NC", "fnc", null],
  [9129, "Wolverine Works", "USA", "MI", "fim", null],
  [9130, "Bay Bots", "USA", "CA", "ca", "norcal"],
  [9131, "Desert Dynamos", "USA", "CA", "ca", "socal"],
  [9132, "Thumb Area Tech", "USA", "MI", "fim", null],
  [9133, "Lakehead Lasers", "Canada", "ON", "ont", null],
  [9134, "Bluebonnet Bots", "USA", "TX", "fit", null],
  [9135, "Adirondack Automation", "USA", "NY", null, null],
  [9136, "Delta Droids", "Netherlands", null, null, null],
  [9137, "Puget Pilots", "USA", "WA", "pnw", null],
  [9138, "Blue Ridge Bolts", "USA", "NC", "fnc", null],
  [9139, "Upper Peninsula Power", "USA", "MI", "fim", null],
  [9140, "Golden Gate Gears", "USA", "CA", "ca", "norcal"],
];

// --- match rows (MatchRowData plus eight fields) ---
const teamNums = TEAMS.map((t) => t[0]);
const pick = (i, k) => [0, 1, 2].map((j) => teamNums[(i * 7 + k * 3 + j * 11) % teamNums.length]);
const official = EVENTS.filter((e) => e[2] !== 9);

function matchRow(i, board, { offseason = false } = {}) {
  const ev = offseason ? EVENTS[14 + (i % 2)] : official[i % official.length];
  const elim = board === "closest_playoff" || i % 3 === 0;
  const qm = 10 + i;
  const key = elim ? `${ev[0]}_sf${(i % 13) + 1}m1` : `${ev[0]}_qm${qm}`;
  const name = elim ? `Playoff Match ${(i % 13) + 1}` : `Quals ${qm}`;
  let red = Math.round(120 + rand() * 300);
  let blue = Math.round(120 + rand() * 300);
  if (board === "closest_playoff") blue = red - (i % 4);
  if (red === blue && board !== "closest_playoff") blue -= 1;
  const winner = red > blue ? "red" : red < blue ? "blue" : i % 2 ? "red" : "blue";
  const redProb = r2(0.05 + rand() * 0.9);
  const row = {
    key,
    name,
    red: pick(i, 1),
    blue: pick(i, 2),
    red_alliance: null,
    blue_alliance: null,
    red_score: red,
    blue_score: blue,
    winner,
    pred_winner: redProb >= 0.5 ? "red" : "blue",
    red_win_prob: redProb,
    red_score_pred: r1(100 + rand() * 300),
    blue_score_pred: r1(100 + rand() * 300),
    time: 1775840400 + i * 600,
    predicted_time: 1775840412 + i * 600,
    status: "Completed",
    event: ev[0],
    event_name: ev[1],
    week: ev[2],
    elim,
    video: i % 4 === 0 ? null : `vid${board}${i}`,
  };
  const higher = Math.max(red, blue);
  const side = red === blue ? null : red > blue ? "red" : "blue";
  const value = {
    high_score: [1000 - i * 11, side, red, blue],
    combined_score: [1600 - i * 13, null, red, blue],
    losing_score: [800 - i * 9, side === "red" ? "blue" : side === "blue" ? "red" : null, red, blue],
    high_auto_score: [240 - i * 3, side, Math.round(red / 4), Math.round(blue / 4)],
    high_teleop_score: [560 - i * 7, side, Math.round(red / 2), Math.round(blue / 2)],
    high_endgame_score: [300 - i * 4, side, Math.round(red / 5), Math.round(blue / 5)],
    upsets: [r1(1 + i * 0.4), winner, null, null],
    blowouts: [700 - i * 12, winner, null, null],
    closest_playoff: [i % 4, winner, null, null],
  }[board];
  void higher;
  return { ...row, value: value[0], value_side: value[1], red_value: value[2], blue_value: value[3] };
}

const MATCH_BOARDS = [
  "high_score",
  "combined_score",
  "losing_score",
  "high_auto_score",
  "high_teleop_score",
  "high_endgame_score",
  "upsets",
  "blowouts",
  "closest_playoff",
];
const matchBoards = Object.fromEntries(MATCH_BOARDS.map((b) => [b, Array.from({ length: 30 }, (_, i) => matchRow(i, b))]));

// --- team rows ---
function teamRow([team, name, country, state, district, caHalf], i) {
  const matches = 12 + ((i * 5) % 40);
  const w = Math.max(0, matches - 2 - (i % 9));
  const t = i % 5 === 0 ? 1 : 0;
  const l = matches - w - t;
  const winRate = ((w + t / 2) / matches) * 100;
  const expected = 40 + ((i * 17) % 45);
  const gap = winRate - expected;
  const streak = 25 - (i % 25);
  const first = official[i % official.length][0];
  const last = official[(i + 3) % official.length][0];
  const epa = 300 - i * 6.3;
  return {
    team,
    name,
    country,
    state,
    district,
    ca_half: caHalf,
    epa: r1(epa),
    w,
    l,
    t,
    matches,
    events: 2 + (i % 4),
    win_rate: r1(winRate),
    expected: r1(expected),
    gap: r1(gap),
    extra_wins: r1((gap / 100) * matches),
    streak,
    streak_first: `${first}_qm${i + 2}`,
    streak_last: `${last}_qm${i + 40}`,
    streak_first_name: `Quals ${i + 2}`,
    streak_last_name: `Quals ${i + 40}`,
    streak_first_event: first,
    streak_last_event: last,
    streak_events: 2 + (i % 3),
    running: i === 0,
    parts: {
      auto: r1(epa * 0.25),
      teleop: r1(epa * 0.55),
      endgame: r1(epa * 0.2),
      rp_1: r2(0.9 - i * 0.02),
      rp_2: r2(0.8 - i * 0.015),
      rp_3: r2(0.6 - i * 0.01),
    },
    improved:
      i < 20
        ? { pct_start: r1(5 + i * 2), pct_now: r1(95 - i), epa_start: r1(20 + i), epa_now: r1(epa), score: r2(3.5 - i * 0.12) }
        : null,
    off: i % 13 === 1 ? { w: 9, l: 3, t: 0, matches: 12 + (i % 3), events: 2, win_rate: 75.0 } : null,
  };
}
const teamRows = TEAMS.map(teamRow);
const nums = (rows) => rows.map((r) => r.team);
const byDesc = (f) => [...teamRows].sort((a, b) => f(b) - f(a));

const teamOrders = {
  best_records: {
    all: nums(byDesc((r) => r.win_rate)).slice(0, 35),
    offseason: nums(teamRows.filter((r) => r.off)),
  },
  win_rate_vs_expected: {
    above: nums(byDesc((r) => r.gap).filter((r) => r.gap > 0)),
    below: nums(byDesc((r) => -r.gap).filter((r) => r.gap < 0)),
  },
  win_streaks: { all: nums(byDesc((r) => r.streak)).slice(0, 32) },
  most_matches: {
    all: nums(byDesc((r) => r.matches)).slice(0, 33),
    offseason: nums(teamRows.filter((r) => r.off)),
  },
  epa_leaders: Object.fromEntries(
    ["auto", "teleop", "endgame", "rp_1", "rp_2", "rp_3"].map((p) => [p, nums(byDesc((r) => r.parts[p])).slice(0, 32)])
  ),
  most_improved: { all: nums(teamRows.filter((r) => r.improved).sort((a, b) => b.improved.score - a.improved.score)) },
};

const PERCENTILES = {
  total_points: { p99: 280.1, p90: 200.2, p75: 140.4, p25: 50.3 },
  auto_points: { p99: 70.0, p90: 50.0, p75: 35.0, p25: 12.0 },
  teleop_points: { p99: 150.0, p90: 110.0, p75: 77.0, p25: 27.0 },
  endgame_points: { p99: 56.0, p90: 40.0, p75: 28.0, p25: 10.0 },
};

// --- event and region rows ---
const eventRows = official.map((e, i) => ({
  event: e[0],
  name: e[1],
  week: e[2],
  city: e[3],
  country: e[4],
  state: e[5],
  district: e[6],
  ca_half: e[7],
  teams: 30 + i,
  matches: 60 + i * 2,
  correct: 40 + i * 2,
  accuracy: r1(((40 + i * 2) / (60 + i * 2)) * 100),
}));
eventRows.sort((a, b) => a.accuracy - b.accuracy);
const offEventRows = EVENTS.filter((e) => e[2] === 9).map((e, i) => ({
  event: e[0],
  name: e[1],
  week: 9,
  city: e[3],
  country: e[4],
  state: e[5],
  district: e[6],
  ca_half: e[7],
  teams: 24 + i,
  matches: 50 + i,
  correct: 30 + i,
  accuracy: r1(((30 + i) / (50 + i)) * 100),
}));
const median = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  return s.length ? r1(s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2) : null;
};

const REGIONS = [
  ["state", "USA", "CA"],
  ["state", "USA", "MI"],
  ["state", "Canada", "ON"],
  ["state", "USA", "TX"],
  ["state", "USA", "NY"],
  ["country", "Türkiye", null],
  ["state", "USA", "WA"],
  ["state", "USA", "NC"],
  ["state", "Canada", "BC"],
  ["state", "USA", "OR"],
  ["country", "Israel", null],
  ["country", "Mexico", null],
];
const regionRows = REGIONS.map(([kind, country, state], i) => {
  const t = TEAMS[i % TEAMS.length];
  return { kind, country, state, team: t[0], name: t[1], epa: r1(300 - i * 9.5), teams: 120 - i * 7 };
});

const countryRows = [
  ["USA", 300, 250.4, 61.2],
  ["Canada", 60, 210.7, 55.1],
  ["Türkiye", 40, 180.3, 50.9],
  ["Israel", 30, 175.0, 52.4],
  ["Mexico", 12, 120.6, 40.2],
].map(([country, teams, best8, med], i) => ({
  country,
  teams,
  best8,
  median: med,
  team: TEAMS[i][0],
  name: TEAMS[i][1],
  epa: r1(300 - i * 20),
}));

const districtRows = [
  ["fim", 80, 70.4, 220.1, 3],
  ["ont", 50, 65.2, 200.5, 2],
  ["fit", 70, 60.8, 210.0, 2],
  [null, 400, 40.1, 230.2, 5],
].map(([district, teams, med, best8, top100], i) => ({
  district,
  teams,
  median: med,
  best8,
  team: TEAMS[i + 2][0],
  name: TEAMS[i + 2][1],
  epa: r1(280 - i * 15),
  top100,
}));

// --- All time ---
const allTimeRows = TEAMS.slice(0, 15).map(([team, name, country, state, district, caHalf], i) => {
  const matches = 150 + i * 37;
  const w = Math.round(matches * (0.85 - i * 0.02));
  const t = i % 4;
  const l = matches - w - t;
  const first = official[i % official.length][0];
  return {
    team,
    name,
    country,
    state,
    district,
    ca_half: caHalf,
    w,
    l,
    t,
    matches,
    events: 10 + i * 3,
    win_rate: r1(((w + t / 2) / matches) * 100),
    streak: 60 - i * 3,
    streak_first: `2019${first.slice(4)}_qm3`,
    streak_last: `${first}_qm9`,
    streak_first_name: "Quals 3",
    streak_last_name: "Quals 9",
    streak_first_event: `2019${first.slice(4)}`,
    streak_last_event: first,
    streak_events: 5 + i,
    running: i === 2,
  };
});
const allNames = {};
for (const r of allTimeRows) {
  allNames[r.streak_first_event] = `${eventName[r.streak_last_event]} (2019)`;
  allNames[r.streak_last_event] = eventName[r.streak_last_event];
}
const allDesc = (f) => [...allTimeRows].sort((a, b) => f(b) - f(a)).map((r) => r.team);

// --- the files ---
const season = { year: YEAR, breakdown: true, played: true };
const eventNamesOf = (rows) => {
  const out = {};
  for (const r of rows) {
    if (r.streak_first_event) out[r.streak_first_event] = eventName[r.streak_first_event];
    if (r.streak_last_event) out[r.streak_last_event] = eventName[r.streak_last_event];
  }
  return out;
};

// A team boards' pair (the interface's "split in two"): the file of every qualifying team,
// and the cut holding the first 30 of every ranking and only the rows those name; both
// carry `counts`, each ranking's full length. `names` gives an event key's name.
function pair(file, names) {
  const counts = {};
  const orders = {};
  for (const [board, variants] of Object.entries(file.orders)) {
    counts[board] = {};
    orders[board] = {};
    for (const [variant, list] of Object.entries(variants)) {
      counts[board][variant] = list.length;
      orders[board][variant] = list.slice(0, 30);
    }
  }
  const held = new Set(Object.values(orders).flatMap((v) => Object.values(v).flat()));
  const teams = file.teams.filter((r) => held.has(r.team));
  const cutNames = {};
  for (const r of teams) {
    for (const k of [r.streak_first_event, r.streak_last_event]) if (k) cutNames[k] = names[k];
  }
  return { cut: { ...file, event_names: cutNames, teams, orders, counts }, full: { ...file, counts } };
}

const teamsPair = pair(
  { ...season, percentiles: PERCENTILES, event_names: eventNamesOf(teamRows), teams: teamRows, orders: teamOrders },
  eventName
);

const regionsFile = {
  ...season,
  percentiles: { total_points: PERCENTILES.total_points },
  accuracy_median: { all: median(eventRows.map((r) => r.accuracy)), offseason: median(offEventRows.map((r) => r.accuracy)) },
  boards: {
    unpredictable_events: { all: eventRows, offseason: offEventRows },
    best_team_by_region: { all: regionRows },
    strongest_countries: { all: countryRows },
    districts_vs_regionals: { all: districtRows },
  },
};

const matchesFile = { ...season, boards: matchBoards };

const rowOf = (n) => teamRows.find((r) => r.team === n);
const holder = (variant, row, count) => ({ variant, row, count });
const holders = {
  ...season,
  event_names: eventNamesOf(
    [
      teamOrders.best_records.all[0],
      teamOrders.win_rate_vs_expected.above[0],
      teamOrders.win_streaks.all[0],
      teamOrders.most_matches.all[0],
      teamOrders.epa_leaders.auto[0],
      teamOrders.most_improved.all[0],
    ].map(rowOf)
  ),
  holders: {
    ...Object.fromEntries(MATCH_BOARDS.map((b) => [b, holder("all", matchBoards[b][0], 30)])),
    best_records: holder("all", rowOf(teamOrders.best_records.all[0]), teamOrders.best_records.all.length),
    win_rate_vs_expected: holder("above", rowOf(teamOrders.win_rate_vs_expected.above[0]), teamOrders.win_rate_vs_expected.above.length),
    win_streaks: holder("all", rowOf(teamOrders.win_streaks.all[0]), teamOrders.win_streaks.all.length),
    most_matches: holder("all", rowOf(teamOrders.most_matches.all[0]), teamOrders.most_matches.all.length),
    epa_leaders: holder("auto", rowOf(teamOrders.epa_leaders.auto[0]), teamOrders.epa_leaders.auto.length),
    most_improved: holder("all", rowOf(teamOrders.most_improved.all[0]), teamOrders.most_improved.all.length),
    unpredictable_events: holder("all", eventRows[0], eventRows.length),
    best_team_by_region: holder("all", regionRows[0], regionRows.length),
    strongest_countries: holder("all", countryRows[0], countryRows.length),
    districts_vs_regionals: holder("all", districtRows[0], districtRows.length),
  },
};

// 2027 before its first match and before its game's breakdown: 16 boards, every holder empty.
const holders2027 = {
  year: 2027,
  breakdown: false,
  played: false,
  unsettled: [[1772064000000, 1772697600000]],
  event_names: {},
  holders: Object.fromEntries(
    MATCH_BOARDS.filter((b) => !/^high_(auto|teleop|endgame)_score$/.test(b))
      .concat([
        "best_records",
        "win_rate_vs_expected",
        "win_streaks",
        "most_matches",
        "epa_leaders",
        "most_improved",
        "unpredictable_events",
        "best_team_by_region",
        "strongest_countries",
        "districts_vs_regionals",
      ])
      .map((b) => [b, holder(b === "win_rate_vs_expected" ? "above" : b === "epa_leaders" ? "total" : "all", null, 0)])
  ),
};

const allTeamsPair = pair(
  {
    played: true,
    unsettled: [[1772064000000, 1772697600000]],
    event_names: allNames,
    teams: allTimeRows,
    orders: {
      best_records: { all: allDesc((r) => r.win_rate).slice(0, 12) },
      win_streaks: { all: allDesc((r) => r.streak) },
      most_matches: { all: allDesc((r) => r.matches) },
    },
  },
  allNames
);

// The server's answer for 2026, week 3, state MI: the six old keys and three new ones in
// the old rows' shape (empty here: the page reads only `records`), and `records`, the nine
// boards' MatchRows for those filters.
const filtered = Object.fromEntries(
  MATCH_BOARDS.map((b, k) => [b, Array.from({ length: k === 6 ? 4 : 12 }, (_, i) => ({ ...matchRow(i + 40, b), week: 3 }))])
);
const serverAnswer = { ...Object.fromEntries(MATCH_BOARDS.map((b) => [b, []])), records: filtered };

write("records-2026-holders", holders);
write("records-2026-matches", matchesFile);
write("records-2026-teams", teamsPair.cut);
write("records-2026-teams_full", teamsPair.full);
write("records-2026-regions", regionsFile);
write("records-all-teams", allTeamsPair.cut);
write("records-all-teams_full", allTeamsPair.full);
write("records-2027-holders", holders2027);
write("server-noteworthy-2026-week3-MI", serverAnswer);
