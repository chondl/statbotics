// A listed team that has not played a match (leftover 5.7): its team/{n} holds no season,
// and its page says so instead of "Team not found". A number not listed at all reads
// not_found from team/{n} (api/team.tsx) and keeps "Team not found".
import assert from "node:assert/strict";
import { test } from "node:test";

import { homeLine, neverPlayed, neverPlayedLine } from "../src/pagesContent/team/neverPlayed.ts";

const team = (teamYears, extra = {}) => ({
  status: "ok",
  data: {
    team: { team: 11234, name: "New Robots", country: "USA", ...extra },
    team_years: teamYears,
  },
});

test("a listed team with no season has not played; any other answer is not this case", () => {
  assert.equal(neverPlayed(team([])), true);
  assert.equal(neverPlayed(team([{ year: 2024 }])), false);
  assert.equal(neverPlayed({ status: "not_found" }), false);
  assert.equal(neverPlayed({ status: "missing", path: "team/11234" }), false);
});

test("the line names the team by its own number", () => {
  assert.equal(neverPlayedLine("11234"), "Team 11234 has not played a match yet.");
  assert.equal(neverPlayedLine("6238"), "Team 6238 has not played a match yet.");
});

test("the home line joins the parts the team has", () => {
  assert.equal(homeLine({ city: "San Jose", state: "CA", country: "USA" }), "San Jose, CA, USA");
  assert.equal(homeLine({ city: null, state: undefined, country: "Israel" }), "Israel");
  assert.equal(homeLine({ country: "" }), "");
});
