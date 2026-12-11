import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  groupTitle,
  neighbors,
  playOrder,
  roundLabel,
  playoffMatchGroups,
  teamMatchGroups,
} from "../src/components/matchGroups.ts";

const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/event-2026cancmp.json", import.meta.url), "utf8")
);

// The backend's fields for the 8-alliance double-elimination bracket (contract 1.2), as the
// matches note's routing gives them, added to the recorded matches.
const ROUND = { 1: "r1", 2: "r1", 3: "r1", 4: "r1", 5: "r2", 6: "r2", 7: "r2", 8: "r2", 9: "r3", 10: "r3", 11: "r4", 12: "r4", 13: "r5" };
const UPPER = new Set([1, 2, 3, 4, 7, 8, 11]);
function annotate(m) {
  if (!m.elim) return { ...m, display_name: `Quals ${m.match_number}`, playoff_round: null, bracket: null };
  if (m.comp_level === "f") {
    return { ...m, display_name: `Finals ${m.match_number}`, playoff_round: "finals", bracket: null };
  }
  return {
    ...m,
    display_name: `Playoff Match ${m.set_number}`,
    playoff_round: ROUND[m.set_number],
    bracket: UPPER.has(m.set_number) ? "upper" : "lower",
  };
}
const GROUPS = [
  { round: "r1", bracket: "upper", label: "Round 1 · Upper bracket", note: "loser moves to the lower bracket" },
  { round: "r2", bracket: "lower", label: "Round 2 · Lower bracket", note: "loser is eliminated" },
  { round: "r2", bracket: "upper", label: "Round 2 · Upper bracket", note: "loser moves to the lower bracket" },
  { round: "r3", bracket: "lower", label: "Round 3 · Lower bracket", note: "loser is eliminated" },
  { round: "r4", bracket: "upper", label: "Round 4 · Upper bracket final", note: "winner goes to the Finals" },
  { round: "r4", bracket: "lower", label: "Round 4 · Lower bracket", note: "loser is eliminated" },
  { round: "r5", bracket: "lower", label: "Round 5 · Lower bracket final", note: "winner goes to the Finals" },
  { round: "finals", bracket: null, label: "Finals", note: "best of three" },
];
// Recorded order is by time; reverse it so the test shows the series order is imposed.
const playoffs = fixture.matches.filter((m) => m.elim).map(annotate).reverse();

test("round headings in play order, matches in series order", () => {
  const groups = playoffMatchGroups(playoffs, GROUPS);
  assert.deepEqual(
    groups.map((g) => g.title),
    [
      "Round 1 · Upper bracket · loser moves to the lower bracket",
      "Round 2 · Lower bracket · loser is eliminated",
      "Round 2 · Upper bracket · loser moves to the lower bracket",
      "Round 3 · Lower bracket · loser is eliminated",
      "Round 4 · Upper bracket final · winner goes to the Finals",
      "Round 4 · Lower bracket · loser is eliminated",
      "Round 5 · Lower bracket final · winner goes to the Finals",
      "Finals · best of three",
    ]
  );
  assert.deepEqual(
    groups[0].matches.map((m) => m.display_name),
    ["Playoff Match 1", "Playoff Match 2", "Playoff Match 3", "Playoff Match 4"]
  );
  assert.deepEqual(groups[1].matches.map((m) => m.set_number), [5, 6]);
  assert.deepEqual(groups[7].matches.map((m) => m.display_name), ["Finals 1", "Finals 2", "Finals 3"]);
});

test("a heading without a note is the label alone; empty groups are left out", () => {
  assert.equal(groupTitle({ label: "Finals", note: null }), "Finals");
  const early = playoffs.filter((m) => m.set_number <= 4 && m.comp_level === "sf");
  assert.deepEqual(playoffMatchGroups(early, GROUPS).map((g) => g.matches.length), [4]);
});

test("files written before the round group by level as today", () => {
  const legacy = fixture.matches.filter((m) => m.elim);
  const groups = playoffMatchGroups(legacy, null);
  assert.deepEqual(groups.map((g) => g.title), ["Semifinals", "Finals"]);
  assert.equal(groups[0].matches.length, 13);
  // A file with the new keys but no playoff type (2019casj): by level as well.
  assert.deepEqual(playoffMatchGroups(playoffs, null).map((g) => g.title), ["Semifinals", "Finals"]);
});

const ALLIANCES = {
  complete: true,
  division: false,
  list: [1, 2, 3, 4, 5, 6, 7, 8].map((n) => ({
    number: n,
    name: `Alliance ${n}`,
    chip: `A${n}`,
    teams: [n * 100 + 1, n * 100 + 2, n * 100 + 3],
    backup: null,
    win_event: n === 1 ? 0.998 : 0.0003,
    record: null,
  })),
};
const PREDS = [
  { set_number: 1, red: 1, blue: 8, red_score: 210.3, blue_score: 150.1, red_win_prob: 0.82 },
  { set_number: 2, red: 4, blue: 5, red_score: 180.0, blue_score: 181.0, red_win_prob: 0.49 },
  { set_number: 3, red: 2, blue: 7, red_score: 190.0, blue_score: 160.0, red_win_prob: 0.7 },
  { set_number: 4, red: 3, blue: 6, red_score: 170.0, blue_score: 165.0, red_win_prob: 0.55 },
];

test("before the schedule: Round 1 pairings from the published predictions", () => {
  const groups = playoffMatchGroups([], GROUPS, { round1: PREDS, alliances: ALLIANCES, eventKey: "2027cafr", year: 2027 });
  assert.equal(groups.length, 1);
  assert.equal(groups[0].title, "Round 1 · Upper bracket · loser moves to the lower bracket");
  const m = groups[0].matches;
  assert.deepEqual(m.map((x) => x.display_name), ["Playoff Match 1", "Playoff Match 2", "Playoff Match 3", "Playoff Match 4"]);
  assert.deepEqual(m[0].alliances.red.team_keys, [101, 102, 103]);
  assert.deepEqual(m[0].alliances.blue.team_keys, [801, 802, 803]);
  assert.equal(m[0].red_alliance, "A1");
  assert.equal(m[0].blue_alliance, "A8");
  assert.equal(m[0].pred.winner, "red");
  assert.equal(m[1].pred.winner, "blue");
  assert.equal(m[0].pred.red_win_prob, 0.82);
  assert.equal(m[0].key, "");
  assert.equal(m[0].predicted_time, null);
  assert.equal(m[0].status, "Upcoming");
});

test("once the schedule is posted the real matches replace the pairings", () => {
  const scheduled = playoffs.filter((m) => m.set_number <= 2 && m.comp_level === "sf");
  const groups = playoffMatchGroups(scheduled, GROUPS, { round1: PREDS, alliances: ALLIANCES, eventKey: "2026cancmp", year: 2026 });
  const keys = groups[0].matches.map((m) => m.key);
  assert.deepEqual(keys, ["2026cancmp_sf1m1", "2026cancmp_sf2m1", "", ""]);
});

test("a 2-alliance final: the pairing goes under the Finals heading", () => {
  const groups = playoffMatchGroups(
    [],
    [{ round: "finals", bracket: null, label: "Finals", note: "best of three" }],
    {
      round1: [{ set_number: 1, red: 1, blue: 2, red_score: 1, blue_score: 2, red_win_prob: 0.4 }],
      alliances: { ...ALLIANCES, list: ALLIANCES.list.slice(0, 2) },
      eventKey: "2026necmp",
      year: 2026,
    }
  );
  assert.equal(groups[0].title, "Finals · best of three");
  assert.equal(groups[0].matches[0].display_name, "Finals 1");
  assert.equal(groups[0].matches[0].comp_level, "f");
});

test("team page: qualifications, then playoffs under the team's alliance", () => {
  const mine = fixture.matches
    .filter((m) => m.alliances.red.team_keys.includes(254) || m.alliances.blue.team_keys.includes(254))
    .map(annotate);
  const groups = teamMatchGroups(mine, "Alliance 1");
  assert.deepEqual(groups.map((g) => g.title), ["Qualifications", "Playoffs · Alliance 1"]);
  assert.equal(groups[0].matches.every((m) => !m.elim), true);
  assert.deepEqual(teamMatchGroups(mine, null).map((g) => g.title), ["Qualifications", "Playoffs"]);
  // Before the round: by level, as today.
  const legacy = fixture.matches.filter(
    (m) => m.alliances.red.team_keys.includes(254) || m.alliances.blue.team_keys.includes(254)
  );
  assert.deepEqual(teamMatchGroups(legacy, "Alliance 1").map((g) => g.title), ["Qualifications", "Semifinals", "Finals"]);
});

test("the match page's arrows step through quals, then playoffs in play order", () => {
  const all = fixture.matches.map(annotate);
  const order = playOrder(all, GROUPS).map((m) => m.key.split("_")[1]);
  const firstPlayoff = order.indexOf("sf1m1");
  assert.ok(firstPlayoff > 0);
  assert.ok(order.slice(0, firstPlayoff).every((k) => k.startsWith("qm")));
  assert.deepEqual(order.slice(firstPlayoff, firstPlayoff + 5), ["sf1m1", "sf2m1", "sf3m1", "sf4m1", "sf5m1"]);
  assert.deepEqual(order.slice(-3), ["f1m1", "f1m2", "f1m3"]);
  // Before the round: qualification matches only, as today.
  const legacyOrder = playOrder(fixture.matches, null).map((m) => m.key);
  assert.ok(legacyOrder.every((k) => k.includes("_qm")));
});

test("the match page's round line and arrows", () => {
  const all = fixture.matches.map(annotate);
  const sf4 = all.find((m) => m.key === "2026cancmp_sf4m1");
  assert.equal(roundLabel(sf4, GROUPS), "Round 1 · Upper bracket");
  assert.equal(roundLabel(all.find((m) => m.key === "2026cancmp_sf13m1"), GROUPS), "Round 5 · Lower bracket final");
  assert.equal(roundLabel(all.find((m) => m.key === "2026cancmp_f1m2"), GROUPS), "Finals");
  assert.equal(roundLabel(all.find((m) => !m.elim), GROUPS), null);
  assert.equal(roundLabel(sf4, null), null);
  const order = playOrder(all, GROUPS);
  const n = neighbors(order, "2026cancmp_sf4m1");
  assert.equal(n.prev.key, "2026cancmp_sf3m1");
  assert.equal(n.next.key, "2026cancmp_sf5m1");
  assert.equal(neighbors(order, "2026cancmp_f1m3").next, null);
  assert.deepEqual(neighbors(order, "nope"), { prev: null, next: null });
});
