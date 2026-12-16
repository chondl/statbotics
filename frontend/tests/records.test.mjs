// The Records page's pure logic: the 19 boards, the address's parameters, the rows a board
// shows from its record file, and the edge lines (the Records interface, sections 1, 2, 5).
// The fixtures are made-up record files in the interface's shapes (fixtures/records/).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { BOARDS, GROUPS, boardBySlug, breakdownByYear, offeredIn } from "../src/pagesContent/records/boards.ts";
import {
  applyFilter,
  boardsOf,
  edgeLine,
  eventBoardRows,
  eventCount,
  streakEnd,
  hrefFor,
  matchValueClass,
  normalize,
  partsFor,
  queryString,
  showingLine,
  streakSpan,
  showMoreOffered,
  teamBoardRows,
  valueText,
  variantOf,
  visibleCount,
} from "../src/pagesContent/records/logic.ts";

const fixture = (name) =>
  JSON.parse(readFileSync(new URL(`./fixtures/records/${name}.json`, import.meta.url), "utf8"));
const teams = fixture("records-2026-teams");
const regions = fixture("records-2026-regions");
const allTeams = fixture("records-all-teams");
const teamsFull = fixture("records-2026-teams_full");
const allTeamsFull = fixture("records-all-teams_full");

const CURR = 2027;
const ctx = (over = {}) => ({ currYear: CURR, currBreakdown: false, defaultYear: CURR, breakdown: null, ...over });
const b = (slug) => boardBySlug(slug);

test("the 19 boards in the interface's order, with their slugs, keys and groups", () => {
  assert.deepEqual(
    BOARDS.map((x) => [x.slug, x.key, x.group]),
    [
      ["highest-scores", "high_score", "match"],
      ["highest-combined-scores", "combined_score", "match"],
      ["highest-losing-scores", "losing_score", "match"],
      ["highest-auto-scores", "high_auto_score", "match"],
      ["highest-teleop-scores", "high_teleop_score", "match"],
      ["highest-endgame-scores", "high_endgame_score", "match"],
      ["biggest-upsets", "upsets", "match"],
      ["biggest-blowouts", "blowouts", "match"],
      ["closest-playoff-finishes", "closest_playoff", "match"],
      ["best-records", "best_records", "team"],
      ["win-rate-against-expectation", "win_rate_vs_expected", "team"],
      ["win-streaks", "win_streaks", "team"],
      ["most-matches-played", "most_matches", "team"],
      ["epa-leaders", "epa_leaders", "team"],
      ["most-improved-teams", "most_improved", "team"],
      ["most-unpredictable-events", "unpredictable_events", "region"],
      ["best-team-of-each-region", "best_team_by_region", "region"],
      ["strongest-countries", "strongest_countries", "region"],
      ["districts-against-regionals", "districts_vs_regionals", "region"],
    ]
  );
  assert.deepEqual(GROUPS.map((g) => g.label), ["Match records", "Team records", "Event and region records"]);
  assert.deepEqual(BOARDS.filter((x) => x.allTime).map((x) => x.slug), ["best-records", "win-streaks", "most-matches-played"]);
  assert.equal(b("nope"), null);
});

test("a season without a breakdown offers 16 boards: not the auto, teleop and endgame boards", () => {
  assert.equal(boardsOf(true).length, 19);
  const without = boardsOf(false);
  assert.equal(without.length, 16);
  assert.ok(!without.some((x) => /auto|teleop|endgame/.test(x.slug)));
  assert.equal(offeredIn(b("highest-scores"), false), true);
  const curr = { currYear: CURR, currBreakdown: false };
  assert.equal(breakdownByYear(2015, curr), false);
  assert.equal(breakdownByYear(2016, curr), true);
  assert.equal(breakdownByYear(2026, curr), true);
  // Review M5: the current season before its game's breakdown is known (2027 until after
  // kickoff) offers no auto, teleop or endgame board before its file answers either.
  assert.equal(breakdownByYear(2027, curr), false);
  assert.equal(breakdownByYear(2027, { currYear: CURR, currBreakdown: true }), true);
});

test("EPA leaders' parts: the season's, none without a breakdown", () => {
  assert.deepEqual(partsFor(2026, true), ["auto", "teleop", "endgame", "rp_1", "rp_2", "rp_3"]);
  assert.deepEqual(partsFor(2024, true), ["auto", "teleop", "endgame", "rp_1", "rp_2"]);
  assert.deepEqual(partsFor(2027, false), []);
});

test("parameters: year always written, defaults dropped, the order of the interface", () => {
  const p = normalize(b("biggest-upsets"), { year: "2026", week: "3", state: "MI" }, ctx());
  assert.equal(queryString(b("biggest-upsets"), p), "year=2026&week=3&state=MI");
  assert.equal(hrefFor(b("biggest-upsets"), p), "/records/biggest-upsets?year=2026&week=3&state=MI");
  // No year in the address: the site's selected year.
  assert.equal(queryString(b("highest-scores"), normalize(b("highest-scores"), {}, ctx({ defaultYear: 2025 }))), "year=2025");
  // All, Above and Auto are defaults and are dropped.
  const team = normalize(b("win-rate-against-expectation"), { year: "2026", side: "above" }, ctx());
  assert.equal(queryString(b("win-rate-against-expectation"), team), "year=2026");
  const below = normalize(b("win-rate-against-expectation"), { year: "2026", side: "below" }, ctx());
  assert.equal(queryString(b("win-rate-against-expectation"), below), "year=2026&side=below");
  const part = normalize(b("epa-leaders"), { year: "2026", part: "auto" }, ctx());
  assert.equal(queryString(b("epa-leaders"), part), "year=2026");
  const rp = normalize(b("epa-leaders"), { year: "2026", part: "rp_3" }, ctx());
  assert.equal(queryString(b("epa-leaders"), rp), "year=2026&part=rp_3");
  // Every filter of a match board, in order.
  const all = normalize(
    b("highest-scores"),
    { playoff: "elim", district: "norcal", year: "2026", week: "9", country: "USA", state: "CA" },
    ctx()
  );
  assert.equal(queryString(b("highest-scores"), all), "year=2026&week=9&country=USA&state=CA&district=norcal&playoff=elim");
});

test("parameters a board does not offer are dropped", () => {
  const q = { year: "2026", week: "3", country: "USA", state: "MI", district: "fim", playoff: "qual", side: "below", part: "teleop" };
  const s = (slug) => queryString(b(slug), normalize(b(slug), q, ctx()));
  assert.equal(s("closest-playoff-finishes"), "year=2026&week=3&country=USA&state=MI&district=fim");
  assert.equal(s("win-streaks"), "year=2026&country=USA&state=MI&district=fim");
  assert.equal(s("win-rate-against-expectation"), "year=2026&country=USA&state=MI&district=fim&side=below");
  assert.equal(s("epa-leaders"), "year=2026&country=USA&state=MI&district=fim&part=teleop");
  assert.equal(s("most-unpredictable-events"), "year=2026&week=3&country=USA&state=MI&district=fim");
  assert.equal(s("best-team-of-each-region"), "year=2026&country=USA&state=MI");
  assert.equal(s("strongest-countries"), "year=2026");
  assert.equal(s("districts-against-regionals"), "year=2026");
  // Best records and Most matches played list only All and Offseason.
  assert.equal(s("best-records"), "year=2026&country=USA&state=MI&district=fim");
  assert.equal(queryString(b("best-records"), normalize(b("best-records"), { year: "2026", week: "9" }, ctx())), "year=2026&week=9");
  // The All records view takes the year only.
  assert.equal(queryString(null, normalize(null, q, ctx())), "year=2026");
  assert.equal(hrefFor(null, normalize(null, q, ctx())), "/records?year=2026");
  // Values outside a parameter's list are dropped.
  assert.equal(
    queryString(b("highest-scores"), normalize(b("highest-scores"), { year: "2026", week: "12", playoff: "x" }, ctx())),
    "year=2026"
  );
});

test("All time: only on boards 10, 12 and 13, with no week; elsewhere it becomes the current season", () => {
  const p = normalize(b("best-records"), { year: "all", week: "9", state: "CA" }, ctx());
  assert.equal(p.year, "all");
  assert.equal(queryString(b("best-records"), p), "year=all&state=CA");
  assert.equal(queryString(b("epa-leaders"), normalize(b("epa-leaders"), { year: "all" }, ctx())), "year=2027");
  assert.equal(queryString(null, normalize(null, { year: "all" }, ctx())), "year=2027");
  // Moving to a board without All time.
  assert.equal(hrefFor(b("win-rate-against-expectation"), p, ctx()), "/records/win-rate-against-expectation?year=2027&state=CA");
  // A season the site does not hold is the selected year.
  for (const y of ["2021", "2001", "2028", "abc"]) {
    assert.equal(normalize(b("highest-scores"), { year: y }, ctx({ defaultYear: 2024 })).year, 2024, y);
  }
});

test("moving to another board keeps what it offers and drops the rest", () => {
  const p = normalize(b("biggest-upsets"), { year: "2026", week: "3", state: "MI", playoff: "elim" }, ctx());
  assert.equal(hrefFor(b("highest-scores"), p, ctx()), "/records/highest-scores?year=2026&week=3&state=MI&playoff=elim");
  assert.equal(hrefFor(b("win-streaks"), p, ctx()), "/records/win-streaks?year=2026&state=MI");
  assert.equal(hrefFor(b("best-records"), p, ctx()), "/records/best-records?year=2026&state=MI");
  assert.equal(hrefFor(null, p, ctx()), "/records?year=2026");
});

test("without a breakdown EPA leaders has no part", () => {
  const p = normalize(b("epa-leaders"), { year: "2027", part: "teleop" }, ctx({ breakdown: false }));
  assert.equal(p.part, null);
  assert.equal(queryString(b("epa-leaders"), p), "year=2027");
  assert.equal(variantOf(b("epa-leaders"), p, false), "total");
  // Before the file says, a past season from 2016 is taken to have one, and the current
  // season only once its game's breakdown is known.
  assert.equal(normalize(b("epa-leaders"), { year: "2026", part: "teleop" }, ctx()).part, "teleop");
  assert.equal(normalize(b("epa-leaders"), { year: "2027", part: "teleop" }, ctx()).part, null);
  assert.equal(
    normalize(b("epa-leaders"), { year: "2027", part: "teleop" }, ctx({ currBreakdown: true })).part,
    "teleop"
  );
  assert.equal(normalize(b("epa-leaders"), { year: "2010", part: "teleop" }, ctx()).part, null);
});

test("each board's variant", () => {
  const v = (slug, q, breakdown = true) => variantOf(b(slug), normalize(b(slug), { year: "2026", ...q }, ctx()), breakdown);
  assert.equal(v("best-records", {}), "all");
  assert.equal(v("best-records", { week: "9" }), "offseason");
  assert.equal(v("most-matches-played", { week: "9" }), "offseason");
  assert.equal(v("win-rate-against-expectation", {}), "above");
  assert.equal(v("win-rate-against-expectation", { side: "below" }), "below");
  assert.equal(v("epa-leaders", {}), "auto");
  assert.equal(v("epa-leaders", { part: "rp_2" }), "rp_2");
  assert.equal(v("win-streaks", {}), "all");
  assert.equal(v("most-improved-teams", {}), "all");
  assert.equal(v("most-unpredictable-events", { week: "9" }), "offseason");
  assert.equal(v("most-unpredictable-events", { week: "3" }), "all");
  assert.equal(v("strongest-countries", {}), "all");
});

test("filters: a country clears state and district; a district clears country and state", () => {
  const p = normalize(b("highest-scores"), { year: "2026", country: "USA", state: "MI" }, ctx());
  assert.deepEqual(
    [applyFilter(p, "country", "Canada").country, applyFilter(p, "country", "Canada").state],
    ["Canada", null]
  );
  const d = applyFilter(p, "district", "fim");
  assert.deepEqual([d.country, d.state, d.district], [null, null, "fim"]);
  const s = applyFilter(d, "state", "TX");
  assert.deepEqual([s.state, s.district], ["TX", null]);
  assert.equal(applyFilter(p, "week", "3").week, 3);
  assert.equal(applyFilter(applyFilter(p, "week", "3"), "week", "").week, null);
  assert.equal(applyFilter(p, "playoff", "qual").playoff, "qual");
});

test("a team board: the first 30 of its ranking with no region; with one, every qualifying team narrowed by home, first 30; the page never sorts", () => {
  const board = b("best-records");
  const p = normalize(board, { year: "2026" }, ctx());
  const all = teamBoardRows(teams, board, "all", p);
  assert.deepEqual(all.rows.map((r) => r.team), teams.orders.best_records.all.slice(0, 30));
  assert.equal(all.total, 35, "the line's total is the ranking's count");
  assert.equal(all.qualifying, 35);
  // Region: the team's home.
  const mi = teamBoardRows(teamsFull, board, "all", normalize(board, { year: "2026", state: "MI" }, ctx()));
  assert.ok(mi.rows.length > 0 && mi.rows.every((r) => r.state === "MI"));
  assert.deepEqual(
    mi.rows.map((r) => r.team),
    teamsFull.orders.best_records.all.filter((n) => teamsFull.teams.find((t) => t.team === n).state === "MI")
  );
  const norcal = teamBoardRows(teamsFull, board, "all", normalize(board, { year: "2026", district: "norcal" }, ctx()));
  assert.ok(norcal.rows.length > 0 && norcal.rows.every((r) => r.district === "ca" && r.ca_half === "norcal"));
  const regionals = teamBoardRows(teamsFull, board, "all", normalize(board, { year: "2026", district: "regionals" }, ctx()));
  assert.ok(regionals.rows.length > 0 && regionals.rows.every((r) => r.district === null));
  const turkiye = teamBoardRows(teamsFull, board, "all", normalize(board, { year: "2026", country: "Türkiye" }, ctx()));
  assert.ok(turkiye.rows.length > 0 && turkiye.rows.every((r) => r.country === "Türkiye"));
  // Europe holds the Netherlands and not Türkiye, as on the Teams page.
  const europe = teamBoardRows(teamsFull, b("win-streaks"), "all", normalize(b("win-streaks"), { year: "2026", country: "Europe" }, ctx()));
  assert.deepEqual(europe.rows.map((r) => r.country), ["Netherlands"]);
  // With a region the line's total is the narrowed count, not capped; the rows are 30.
  assert.equal(mi.total, mi.rows.length);
  const many = Array.from({ length: 40 }, (_, i) => ({ team: 100 + i, state: i % 7 ? "CA" : "OR", country: "USA" }));
  const big = {
    teams: many,
    orders: { win_streaks: { all: many.map((r) => r.team) } },
    counts: { win_streaks: { all: 40 } },
  };
  const ca = teamBoardRows(big, b("win-streaks"), "all", normalize(b("win-streaks"), { year: "2026", state: "CA" }, ctx()));
  assert.deepEqual([ca.rows.length, ca.total, ca.qualifying], [30, 34, 40]);
  // Offseason ranks offseason records.
  assert.deepEqual(teamBoardRows(teams, board, "offseason", p).rows.map((r) => r.team), teams.orders.best_records.offseason);
  // All time rows.
  const at = teamBoardRows(allTeams, b("win-streaks"), "all", normalize(b("win-streaks"), { year: "all" }, ctx()));
  assert.deepEqual(at.rows.map((r) => r.team), allTeams.orders.win_streaks.all);
  const atCa = teamBoardRows(allTeamsFull, b("win-streaks"), "all", normalize(b("win-streaks"), { year: "all", state: "CA" }, ctx()));
  assert.ok(atCa.rows.length > 0 && atCa.rows.every((r) => r.state === "CA"));
  // Both files of a pair give the same count.
  assert.deepEqual(teams.counts, teamsFull.counts);
  // A file without the variant's count is an error.
  const noCount = { ...teams, counts: { ...teams.counts, best_records: {} } };
  assert.throws(() => teamBoardRows(noCount, board, "all", p));
});

test("a ranking that names a team the file does not hold is an error, not a shorter board", () => {
  const broken = { ...teams, orders: { ...teams.orders, win_streaks: { all: [1] } } };
  assert.throws(() => teamBoardRows(broken, b("win-streaks"), "all", normalize(b("win-streaks"), { year: "2026" }, ctx())));
  const noVariant = { ...teams, orders: { ...teams.orders, win_streaks: {} } };
  assert.throws(() => teamBoardRows(noVariant, b("win-streaks"), "all", normalize(b("win-streaks"), { year: "2026" }, ctx())));
});

test("event and region boards narrow their rows from the file", () => {
  const ev = b("most-unpredictable-events");
  const p = normalize(ev, { year: "2026" }, ctx());
  const all = eventBoardRows(regions, ev, "all", p);
  assert.equal(all.total, regions.boards.unpredictable_events.all.length);
  const w2 = eventBoardRows(regions, ev, "all", normalize(ev, { year: "2026", week: "2" }, ctx()));
  assert.ok(w2.rows.length > 0 && w2.rows.every((r) => r.week === 2));
  const ca = eventBoardRows(regions, ev, "all", normalize(ev, { year: "2026", state: "CA" }, ctx()));
  assert.ok(ca.rows.length > 0 && ca.rows.every((r) => r.state === "CA"));
  const off = eventBoardRows(regions, ev, "offseason", normalize(ev, { year: "2026", week: "9" }, ctx()));
  assert.deepEqual(off.rows, regions.boards.unpredictable_events.offseason);

  const best = b("best-team-of-each-region");
  const bt = eventBoardRows(regions, best, "all", normalize(best, { year: "2026" }, ctx()));
  assert.equal(bt.total, regions.boards.best_team_by_region.all.length, "every region, not capped at 30");
  const canada = eventBoardRows(regions, best, "all", normalize(best, { year: "2026", country: "Canada" }, ctx()));
  assert.ok(canada.rows.length === 2 && canada.rows.every((r) => r.country === "Canada"));
  const countries = eventBoardRows(regions, b("strongest-countries"), "all", normalize(b("strongest-countries"), { year: "2026" }, ctx()));
  assert.equal(countries.total, 5);
});

test("Show More: only above 10 rows; to 30, or every row on Best team of each region; none on boards 18 and 19", () => {
  const up = b("biggest-upsets");
  assert.equal(showMoreOffered(up, 30), true);
  assert.equal(showMoreOffered(up, 10), false);
  assert.equal(visibleCount(up, 30, false), 10);
  assert.equal(visibleCount(up, 30, true), 30);
  assert.equal(visibleCount(up, 4, false), 4);
  assert.equal(showingLine(10, 30), "Showing 10 of 30.");
  assert.equal(showingLine(0, 0), "Showing 0 of 0.");
  assert.equal(visibleCount(b("best-team-of-each-region"), 87, true), 87);
  assert.equal(showMoreOffered(b("strongest-countries"), 25), false);
  assert.equal(visibleCount(b("strongest-countries"), 25, false), 25);
});

test("the edge lines: no matches played, no team at the minimum", () => {
  const unplayed = { year: 2027, played: false, breakdown: false };
  assert.equal(edgeLine(unplayed, b("highest-scores"), 0, 2027), "No matches played yet in 2027");
  assert.equal(edgeLine(unplayed, b("win-streaks"), 0, 2027), "No matches played yet in 2027");
  const played = { year: 2027, played: true, breakdown: false };
  assert.equal(edgeLine(played, b("win-streaks"), 0, 2027), "No team has played 12 matches yet in 2027");
  assert.equal(edgeLine(played, b("best-records"), 0, "all"), "No team has played 100 matches yet");
  assert.equal(edgeLine(played, b("win-streaks"), 3, 2027), null);
  // A board offered with no qualifying row draws an empty table.
  assert.equal(edgeLine(played, b("most-unpredictable-events"), 0, 2027), null);
});

// Review M3: in 2002 teams have 12 matches but none has an earlier season to start from,
// so the 12-match line would be untrue for Most improved teams.
test("Most improved teams with an empty ranking in a played season says why", () => {
  const played = { year: 2002, played: true, breakdown: false };
  assert.equal(
    edgeLine(played, b("most-improved-teams"), 0, 2002),
    "No team is ranked in 2002 yet: Most improved teams needs 12 matches and an earlier season to start from."
  );
  assert.equal(edgeLine(played, b("win-streaks"), 0, 2002), "No team has played 12 matches yet in 2002");
  assert.equal(edgeLine(played, b("most-improved-teams"), 5, 2002), null);
  const unplayed = { year: 2027, played: false, breakdown: false };
  assert.equal(edgeLine(unplayed, b("most-improved-teams"), 0, 2027), "No matches played yet in 2027");
});

// Review M4: counts carry a thousands separator, as the interfaces write them.
test("the showing line separates thousands", () => {
  assert.equal(showingLine(10, 2909), "Showing 10 of 2,909.");
  assert.equal(showingLine(1000, 12345), "Showing 1,000 of 12,345.");
});

// Review S4: a match board's value has one text colour, the side's when it has one.
test("a match board's value box carries one text colour", () => {
  assert.equal(matchValueClass("red"), "bg-green-100 text-red-500");
  assert.equal(matchValueClass("blue"), "bg-green-100 text-blue-600");
  assert.equal(matchValueClass(null), "bg-green-100 text-green-800");
  for (const side of ["red", "blue", null]) {
    assert.equal(matchValueClass(side).split(" ").filter((c) => c.startsWith("text-")).length, 1, String(side));
  }
});

test("a streak's events come from the file's names; a key the names lack is an error", () => {
  const names = { "2026aaa": "Alpha Event", "2026bbb": "Beta Event" };
  assert.equal(streakSpan(names, { streak_first_event: "2026aaa", streak_last_event: "2026bbb" }), "Alpha Event to Beta Event");
  assert.equal(streakSpan(names, { streak_first_event: "2026aaa", streak_last_event: "2026aaa" }), "Alpha Event");
  assert.throws(() => streakSpan(names, { streak_first_event: "2026aaa", streak_last_event: "2026zzz" }));
  // The fixtures' names cover every row's events.
  for (const f of [teams, allTeams]) for (const r of f.teams) if (r.streak) streakSpan(f.event_names, r);
});

test("Win streaks: each end names its event with its match; Events is the count alone", () => {
  const names = { "2026aaa": "Alpha Event", "2026bbb": "Beta Event" };
  const r = {
    streak: 14,
    streak_events: 4,
    streak_first: "2026aaa_qm3",
    streak_first_name: "Quals 3",
    streak_first_event: "2026aaa",
    streak_last: "2026bbb_f1m2",
    streak_last_name: "Final 2",
    streak_last_event: "2026bbb",
  };
  assert.deepEqual(streakEnd(names, r, "first"), { href: "/match/2026aaa_qm3", event: "Alpha Event", match: "Quals 3" });
  assert.deepEqual(streakEnd(names, r, "last"), { href: "/match/2026bbb_f1m2", event: "Beta Event", match: "Final 2" });
  // A streak inside one event names that event at both ends.
  const one = { ...r, streak_events: 1, streak_last: "2026aaa_qm9", streak_last_name: "Quals 9", streak_last_event: "2026aaa" };
  assert.equal(streakEnd(names, one, "first").event, "Alpha Event");
  assert.equal(streakEnd(names, one, "last").event, "Alpha Event");
  assert.equal(eventCount(4), "4 events");
  assert.equal(eventCount(1), "1 event");
  // The fixtures' rows all resolve.
  for (const f of [teams, allTeams]) {
    for (const t of f.teams) if (t.streak) for (const end of ["first", "last"]) assert.ok(streakEnd(f.event_names, t, end).event);
  }
});

test("each board's value as the green box shows it", () => {
  const m = fixture("records-2026-matches").boards;
  assert.equal(valueText(b("biggest-upsets"), m.upsets[0], "all"), `${m.upsets[0].value.toFixed(1)}%`);
  assert.equal(valueText(b("highest-scores"), m.high_score[0], "all"), String(m.high_score[0].value));
  const t = teams.teams[0];
  assert.equal(valueText(b("best-records"), t, "all"), `${t.win_rate.toFixed(1)}%`);
  assert.equal(valueText(b("win-rate-against-expectation"), { ...t, gap: 24.6 }, "above"), "+24.6");
  assert.equal(valueText(b("win-rate-against-expectation"), { ...t, gap: -15 }, "below"), "-15.0");
  assert.equal(valueText(b("win-streaks"), t, "all"), String(t.streak));
  assert.equal(valueText(b("epa-leaders"), t, "auto"), t.parts.auto.toFixed(1));
  assert.equal(valueText(b("epa-leaders"), t, "rp_1"), t.parts.rp_1.toFixed(2));
  assert.equal(valueText(b("epa-leaders"), t, "total"), t.epa.toFixed(1));
  assert.equal(valueText(b("most-improved-teams"), { improved: { score: 3.69 } }, "all"), "+3.69");
  const off = teams.teams.find((r) => r.off);
  assert.equal(valueText(b("most-matches-played"), off, "offseason"), String(off.off.matches));
  assert.equal(valueText(b("most-unpredictable-events"), { accuracy: 65.3 }, "all"), "65.3%");
  assert.equal(valueText(b("best-team-of-each-region"), { epa: 356.9 }, "all"), "356.9");
  assert.equal(valueText(b("strongest-countries"), { best8: 306.7 }, "all"), "306.7");
  assert.equal(valueText(b("districts-against-regionals"), { median: 137.8 }, "all"), "137.8");
});
