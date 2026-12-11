import assert from "node:assert/strict";
import { test } from "node:test";

import {
  chipTitle,
  legacyMatchLabel,
  matchHeading,
  matchLabel,
  matchLabelInPlayoffs,
  matchPageTitle,
} from "../src/components/matchNames.ts";

const sf4m1 = { comp_level: "sf", set_number: 4, match_number: 1, match_name: "Semis 4 Match 1" };

test("the site's name comes from display_name when the file has it", () => {
  assert.equal(matchLabel({ ...sf4m1, display_name: "Playoff Match 4" }), "Playoff Match 4");
  assert.equal(
    matchLabel({ comp_level: "f", set_number: 1, match_number: 4, display_name: "Finals 4 (Overtime)" }),
    "Finals 4 (Overtime)"
  );
});

test("files written before the round keep today's short names", () => {
  assert.equal(matchLabel(sf4m1), "Semis 4-1");
  assert.equal(matchLabel({ ...sf4m1, display_name: null }), "Semis 4-1");
  assert.equal(matchLabel({ comp_level: "qm", set_number: 1, match_number: 13 }), "Quals 13");
  assert.equal(legacyMatchLabel("f", 2, 1), "Finals 1-2");
  assert.equal(legacyMatchLabel("qf", 1, 3), "Quarters 3-1");
  assert.equal(legacyMatchLabel("ef", 1, 8), "Eighths 8-1");
});

test("the browser tab names the match and the event", () => {
  assert.equal(
    matchPageTitle(
      { ...sf4m1, display_name: "Playoff Match 4" },
      "2026 FIRST California Northern State Championship"
    ),
    "Playoff Match 4 - 2026 FIRST California Northern State Championship - Statbotics"
  );
  // Before the season is reprocessed the title uses the name the page heading shows.
  assert.equal(matchPageTitle(sf4m1, "2026 X"), "Semis 4 Match 1 - 2026 X - Statbotics");
});

const cmptx = {
  complete: true,
  division: true,
  list: [
    { number: 1, name: "Archimedes", chip: "ARC", teams: [1, 2, 3, 4], backup: null, win_event: null, record: null },
    { number: 3, name: "Daly", chip: "DAL", teams: [5, 6, 7, 8], backup: null, win_event: null, record: null },
  ],
};

test("a chip names its alliance in full", () => {
  assert.equal(chipTitle("DAL", cmptx), "Daly");
  assert.equal(chipTitle("A3", null), "Alliance 3");
  assert.equal(chipTitle("A3", undefined), "Alliance 3");
  const partial = {
    complete: false,
    division: false,
    list: [{ number: 2, name: null, chip: "A2", teams: [9470], backup: null, win_event: null, record: null }],
  };
  assert.equal(chipTitle("A2", partial), "Alliance 2");
  // A chip the list does not hold keeps its text.
  assert.equal(chipTitle("NEW", cmptx), "NEW");
});

test("where the context already says playoff, a playoff match is just a match", () => {
  const m = (display_name) => ({ display_name, comp_level: "sf", set_number: 12, match_number: 1 });
  assert.equal(matchLabelInPlayoffs(m("Playoff Match 12")), "Match 12");
  assert.equal(matchLabelInPlayoffs(m("Playoff Match 5 (Play 2)")), "Match 5 (Play 2)");
  for (const name of ["Finals 1", "Finals 4 (Overtime)", "Round Robin Match 3", "Quarterfinal 1 Match 2", "Quals 12"]) {
    assert.equal(matchLabelInPlayoffs(m(name)), name);
  }
  // The full name everywhere else.
  assert.equal(matchLabel(m("Playoff Match 12")), "Playoff Match 12");
  assert.equal(matchHeading(m("Playoff Match 12")), "Playoff Match 12");
});
