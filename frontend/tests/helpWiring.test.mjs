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
  "event.simulation": "pagesContent/event/[event_id]/simulation.tsx",
  "event.sos": "pagesContent/event/[event_id]/sos.tsx",
  "team.summary": "pagesContent/team/summaryOverview.tsx",
  "team.overview": "pagesContent/team/overview.tsx",
  "team.figures": "pagesContent/team/figures.tsx",
  match: "pagesContent/match/[match_id]/summary.tsx",
  "matches.upcoming": "pagesContent/matches/upcoming.tsx",
  "matches.noteworthy": "pagesContent/matches/noteworthy.tsx",
  "compare.this_year": "pagesContent/compare/singleYear.tsx",
  "compare.all_time": "pagesContent/compare/multiYear.tsx",
};

function sourceFiles(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.tsx?$/.test(name) ? [path] : [];
  });
}

// The keys a file hands to a help button: `panel="key"`, or quoted keys inside
// `panel={…}` on one line (a choice between two keys).
function panelKeysIn(text) {
  const keys = [];
  for (const m of text.matchAll(/panel="([^"]+)"/g)) keys.push(m[1]);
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
