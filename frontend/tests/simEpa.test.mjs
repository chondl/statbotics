import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { simulationEPAs, startEPA } from "../src/pagesContent/event/[event_id]/simEpa.ts";

const event = JSON.parse(
  readFileSync(new URL("./fixtures/event-2026cancmp.json", import.meta.url), "utf8")
);

test("before the schedule, the EPA column is each team's EPA on arrival, not after the event", () => {
  // 1678 at 2026cancmp: the run used 358.7; the column used to show 274.3.
  const epas = simulationEPAs(event.team_events, event.matches, event.team_matches, -1);
  assert.equal(epas[1678], 358.72);
  assert.equal(
    simulationEPAs(event.team_events, event.matches, event.team_matches, 0)[1678],
    358.72
  );
});

test("from a starting point, each team's EPA after the last kept match it played", () => {
  const quals = event.matches
    .filter((m) => !m.elim)
    .sort((a, b) => a.match_number - b.match_number);
  const qm4 = quals.findIndex((m) => m.key === "2026cancmp_qm4");
  const qm25 = quals.findIndex((m) => m.key === "2026cancmp_qm25");
  const at = (index) =>
    simulationEPAs(event.team_events, event.matches, event.team_matches, index)[1678];
  assert.equal(at(qm4), 358.72); // qm4 not yet kept
  assert.equal(at(qm4 + 1), 335);
  assert.equal(at(qm25), 335);
  assert.equal(at(qm25 + 1), 302.29);
});

test("a team with no start EPA falls back to its EPA here; playoff matches never count", () => {
  assert.equal(
    startEPA({ team: 1, epa: { breakdown: { total_points: 40 }, stats: { start: null } } }),
    40
  );
  assert.equal(startEPA({ team: 1 }), 0);
  const epas = simulationEPAs(
    [{ team: 1, epa: { stats: { start: 10 } } }],
    [{ key: "f1m1", elim: true, match_number: 1 }],
    [{ team: 1, match: "f1m1", elim: true, epa: 10, post_epa: 99 }],
    5
  );
  assert.equal(epas[1], 10);
});
