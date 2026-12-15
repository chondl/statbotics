import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { HELP_PANEL_KEYS } from "../src/help/panels.ts";

const SRC = join(dirname(fileURLToPath(import.meta.url)), "..", "src");

// Every tab the spec's table of panels names (item 3), with the file that places its help
// button. A page that should have help names a declared key here; every declared key is
// placed by some page.
const WIRING = {
  home: "pagesContent/home/parts.tsx",
  "teams.insights": "pagesContent/teams/insightsTable.tsx",
  "teams.breakdown": "pagesContent/teams/breakdownTable.tsx",
  "teams.bubble": "pagesContent/teams/tabs.tsx",
  "teams.figures": "pagesContent/teams/figures.tsx",
  "events.summary": "pagesContent/events/summary.tsx",
  "events.table": "pagesContent/events/insightsTable.tsx",
  "event.insights": "pagesContent/event/[event_id]/insightsTable.tsx",
  "event.breakdown": "pagesContent/event/[event_id]/tabs.tsx",
  "event.bubble": "pagesContent/event/[event_id]/tabs.tsx",
  "event.qual_matches": "pagesContent/event/[event_id]/matches.tsx",
  "event.alliances": "pagesContent/event/[event_id]/alliances.tsx",
  "event.playoff_matches": "pagesContent/event/[event_id]/matches.tsx",
  "event.figures": "pagesContent/event/[event_id]/figures.tsx",
  "event.simulation": "pagesContent/event/[event_id]/tabs.tsx",
  "event.sos": "pagesContent/event/[event_id]/sos.tsx",
  "team.summary": "pagesContent/team/summaryOverview.tsx",
  "team.overview": "pagesContent/team/tabs.tsx",
  "team.figures": "pagesContent/team/figures.tsx",
  match: "pagesContent/match/[match_id]/summary.tsx",
  "matches.upcoming": "pagesContent/matches/tabs.tsx",
  "matches.noteworthy": "pagesContent/matches/noteworthy.tsx",
  "compare.this_year": "pagesContent/compare/tabs.tsx",
  "compare.all_time": "pagesContent/compare/tabs.tsx",
  // Each Records board names its panel in the board table; the board's title line
  // (pagesContent/records/board.tsx) places the help button of the open board.
  ...Object.fromEntries(
    [
      "high_score",
      "combined_score",
      "losing_score",
      "high_auto_score",
      "high_teleop_score",
      "high_endgame_score",
      "upsets",
      "blowouts",
      "closest_playoff",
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
    ].map((k) => [`records.${k}`, "pagesContent/records/boards.ts"])
  ),
};

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.tsx?$/.test(name) ? [path] : [];
  });
}

// The keys a file hands to a help button: `panel="key"`, a tab's `panel: "key"` (its help
// button sits on the tab row), or quoted keys inside `panel={…}` on one line (a choice
// between two keys).
function panelKeysIn(text) {
  const keys = [];
  for (const m of text.matchAll(/panel="([^"]+)"/g)) keys.push(m[1]);
  for (const m of text.matchAll(/panel: "([^"]+)"/g)) keys.push(m[1]);
  for (const m of text.matchAll(/panel=\{([^}\n]*)\}/g)) {
    for (const q of m[1].matchAll(/"([^"]+)"/g)) keys.push(q[1]);
  }
  return keys;
}

test("every declared help panel has a page that places it, and only declared keys are placed", () => {
  assert.deepEqual(Object.keys(WIRING).sort(), [...HELP_PANEL_KEYS].sort());
  for (const [key, file] of Object.entries(WIRING)) {
    const text = readFileSync(join(SRC, file), "utf8");
    assert.ok(panelKeysIn(text).includes(key), `${file} places no help button for ${key}`);
  }
  const declared = new Set(HELP_PANEL_KEYS);
  for (const path of sourceFiles(SRC)) {
    for (const key of panelKeysIn(readFileSync(path, "utf8"))) {
      assert.ok(declared.has(key), `${relative(SRC, path)} uses undeclared help panel ${key}`);
    }
  }
});

test("the event page's Playoff Matches tab answers old #elim-matches links", () => {
  const text = readFileSync(join(SRC, "pagesContent/event/[event_id]/tabs.tsx"), "utf8");
  assert.match(text, /title: "Playoff Matches",[\s\S]{0,120}aliases: \["elim-matches"\]/);
});

// A tab's heading must not repeat the tab's own name; the tab row carries the help button.
test("no tab repeats its name as a heading", () => {
  for (const [file, title] of [
    ["pagesContent/team/overview.tsx", "Overview"],
    ["pagesContent/teams/tabs.tsx", "Bubble Chart"],
    ["pagesContent/event/[event_id]/tabs.tsx", "Bubble Chart"],
    ["pagesContent/event/[event_id]/simulation.tsx", "Simulation"],
    ["pagesContent/matches/upcoming.tsx", "Upcoming"],
    ["pagesContent/compare/singleYear.tsx", "This Year"],
    ["pagesContent/compare/multiYear.tsx", "All Time"],
  ]) {
    const text = readFileSync(join(SRC, file), "utf8");
    assert.ok(!text.includes("<TitleLine"), `${file} still has a title line for ${title}`);
  }
});

// The event page's team tables open at 50 rows, and so do the Teams page's (their own
// setting, tested in firstView.test.mjs); the Events page's table and the team page's
// summary keep the default of 10.
test("the event page's team tables set their rows per page; the Events page's table and the team summary do not", () => {
  for (const f of ["insightsTable", "sos", "simulation", "tabs"]) {
    const text = readFileSync(join(SRC, "pagesContent/event/[event_id]", `${f}.tsx`), "utf8");
    assert.ok(text.includes("rowsPerPage={EVENT_ROWS_PER_PAGE}"), `${f}.tsx opens at the default`);
  }
  for (const f of ["pagesContent/events/insightsTable.tsx", "pagesContent/team/summaryOverview.tsx"]) {
    assert.ok(!readFileSync(join(SRC, f), "utf8").includes("rowsPerPage"), `${f} changes its rows per page`);
  }
});

// Tables whose rows come from many events draw no alliance chips.
test("the Noteworthy and Upcoming tabs draw no alliance chips; the team match list does", () => {
  for (const f of ["pagesContent/matches/noteworthy.tsx", "pagesContent/matches/upcoming.tsx"]) {
    assert.ok(readFileSync(join(SRC, f), "utf8").includes("showChips={false}"), `${f} draws chips`);
  }
  assert.ok(!readFileSync(join(SRC, "pagesContent/team/overview.tsx"), "utf8").includes("showChips"));
});
