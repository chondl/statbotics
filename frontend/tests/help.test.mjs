import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { linksOf, parseInline } from "../src/help/inline.ts";
import {
  BLOG_ANCHORS,
  FOOTER,
  HELP_PANEL_KEYS,
  fillSeason,
  getPanel,
} from "../src/help/panels.ts";
import { helpYear, isBeforeWeek1 } from "../src/help/route.ts";

const CURR = 2027;
const ctx = (year, beforeWeek1 = false) => ({ year, currYear: CURR, beforeWeek1 });
const text = (panel) => panel.sections.flat().join("\n");
const has = (panel, s) => text(panel).includes(s);

const RP_2026 = ["Energized RP", "Supercharged RP", "Traversal RP"];
const RP_2024 = ["Melody RP", "Ensemble RP"];

// The contract's 22 keys less the Noteworthy tab's (removed with the tab; the Records boards
// have their own), the two Figures panels and the 19 Records boards.
test("the contract's 21 remaining keys, the two Figures panels and the 19 Records boards each give a titled panel", () => {
  assert.equal(HELP_PANEL_KEYS.length, 23 + 19);
  for (const key of HELP_PANEL_KEYS) {
    for (const year of [2005, 2015, 2016, 2024, 2026, 2027]) {
      for (const before of [false, true]) {
        const p = getPanel(key, ctx(year, before));
        assert.equal(typeof p.title, "string", key);
        assert.equal(p.title.length > 0, true, key);
        assert.equal(p.sections.length > 0, true, key);
        assert.equal(p.footer, FOOTER);
      }
    }
  }
});

test("Auto, Teleop, Endgame and RP sections only from 2016", () => {
  assert.equal(has(getPanel("teams.insights", ctx(2015)), "**RP columns**"), false);
  assert.equal(has(getPanel("teams.insights", ctx(2015)), "Auto, Teleop and Endgame EPA"), false);
  assert.equal(has(getPanel("teams.insights", ctx(2016)), "**RP columns**"), true);
  assert.equal(has(getPanel("event.insights", ctx(2010)), "**RP columns**"), false);
  assert.equal(has(getPanel("match", ctx(2015)), "RP1"), false);
  assert.equal(has(getPanel("event.figures", ctx(2015)), "Each bar splits"), false);
  assert.equal(has(getPanel("event.figures", ctx(2016)), "Each bar splits"), true);
  assert.equal(has(getPanel("teams.bubble", ctx(2015)), "across is EPA and up is Wins"), true);
  assert.equal(has(getPanel("teams.bubble", ctx(2016)), "Teleop EPA"), true);
});

test("past seasons explain Normalized EPA, the current season Unitless EPA", () => {
  const past = getPanel("teams.insights", ctx(2026));
  const curr = getPanel("teams.insights", ctx(2027));
  assert.equal(has(past, "**Normalized EPA** puts every season"), true);
  assert.equal(has(past, "Unitless EPA"), false);
  assert.equal(has(curr, "**Unitless EPA** turns EPA"), true);
  assert.equal(has(curr, "Normalized EPA** puts"), false);
  assert.equal(has(curr, "Hide Projections removes these rows."), true);
  assert.equal(has(past, "Hide Projections"), false);
  assert.equal(has(getPanel("event.insights", ctx(2026)), "**Normalized EPA**"), true);
  assert.equal(has(getPanel("event.insights", ctx(2027)), "**Unitless EPA**"), true);
});

test("the Before Week 1 note: current season, before Week 1 results only", () => {
  assert.equal(has(getPanel("teams.insights", ctx(2027, true)), "**Before Week 1**"), true);
  assert.equal(has(getPanel("teams.insights", ctx(2027, false)), "Before Week 1"), false);
  assert.equal(has(getPanel("teams.insights", ctx(2026, true)), "Before Week 1"), false);
});

test("Breakdown: the 2026 section in 2026, the general one otherwise; the two first sentences", () => {
  assert.equal(has(getPanel("teams.breakdown", ctx(2026)), "**2026 columns**"), true);
  assert.equal(has(getPanel("teams.breakdown", ctx(2025)), "**2026 columns**"), false);
  assert.equal(has(getPanel("teams.breakdown", ctx(2024)), "**Columns**"), true);
  assert.equal(getPanel("event.breakdown", ctx(2026)).sections[0].startsWith("Each team's EPA at this event"), true);
});

test("choice 4: the sentences explaining the four fixed faults are gone", () => {
  assert.equal(has(getPanel("teams.breakdown", ctx(2026)), "ignore their color"), false);
  assert.equal(has(getPanel("event.insights", ctx(2026)), "higher than the official figure"), false);
  assert.equal(has(getPanel("event.simulation", ctx(2026)), "not the EPA the run used"), false);
});

test("RP names and labels are filled in per season", () => {
  const m26 = fillSeason(getPanel("match", ctx(2026)), RP_2026);
  assert.equal(
    has(m26, "RP1, RP2 and RP3 are the season's bonus ranking points (Energized RP, Supercharged RP, Traversal RP)."),
    true
  );
  const m24 = fillSeason(getPanel("match", ctx(2024)), RP_2024);
  assert.equal(has(m24, "RP1 and RP2 are the season's bonus ranking points (Melody RP, Ensemble RP)."), true);
  const t = fillSeason(getPanel("teams.insights", ctx(2026)), RP_2026);
  assert.equal(has(t, "**RP columns** (Energized RP, Supercharged RP, Traversal RP)"), true);
  for (const key of HELP_PANEL_KEYS) {
    assert.equal(text(fillSeason(getPanel(key, ctx(2026)), RP_2026)).includes("{"), false, key);
  }
});

test("every panel link target is a declared blog anchor", () => {
  const seen = new Set();
  for (const key of HELP_PANEL_KEYS) {
    for (const year of [2015, 2016, 2026, 2027]) {
      for (const before of [false, true]) {
        const p = getPanel(key, ctx(year, before));
        for (const href of [...linksOf(text(p)), ...linksOf(p.footer)]) {
          assert.equal(BLOG_ANCHORS.includes(href), true, `${key}: ${href}`);
          seen.add(href);
        }
      }
    }
  }
  assert.deepEqual([...seen].sort(), [...BLOG_ANCHORS].sort(), "every declared anchor is used");
});

test("every declared blog anchor exists in the blog's source", () => {
  const files = {
    "/blog/intro": "../src/pagesContent/blog/intro/main.tsx",
    "/blog/epa": "../src/pages/blog/epa/index.tsx",
    "/blog/models": "../src/pages/blog/models/index.tsx",
    "/blog/sos": "../src/pages/blog/sos/index.tsx",
  };
  for (const anchor of BLOG_ANCHORS) {
    const [page, id] = anchor.split("#");
    assert.equal(page in files, true, anchor);
    if (!id) continue;
    const src = readFileSync(new URL(files[page], import.meta.url), "utf8");
    assert.equal(src.includes(`id="${id}"`), true, `${anchor} has no id in ${files[page]}`);
  }
});

test("inline markup: bold, links, chips", () => {
  assert.deepEqual(parseInline("A **b** [c](/d) `e` f"), [
    { kind: "text", text: "A " },
    { kind: "bold", text: "b" },
    { kind: "text", text: " " },
    { kind: "link", text: "c", href: "/d" },
    { kind: "text", text: " " },
    { kind: "chip", text: "e" },
    { kind: "text", text: " f" },
  ]);
  assert.deepEqual(parseInline("plain"), [{ kind: "text", text: "plain" }]);
});

test("a panel's season comes from the page address", () => {
  assert.equal(helpYear("/event/2026cancmp", CURR), 2026);
  assert.equal(helpYear("/match/2019casj_qm1", CURR), 2019);
  assert.equal(helpYear("/team/254/2024", CURR), 2024);
  assert.equal(helpYear("/team/254", CURR), CURR);
  assert.equal(helpYear("/teams", 2025), 2025);
  assert.equal(helpYear("/", CURR), CURR);
});

test("before Week 1 when no team-year has a played match", () => {
  assert.equal(isBeforeWeek1([{ record: { wins: 0, losses: 0, ties: 0, count: 0 } }]), true);
  assert.equal(isBeforeWeek1([{ record: { count: 0 } }, { record: { count: 3 } }]), false);
  assert.equal(isBeforeWeek1([{ record: { wins: 1, losses: 0, ties: 0 } }]), false);
  assert.equal(isBeforeWeek1([]), false);
  assert.equal(isBeforeWeek1(null), false);
});

// R4.9: one panel per Records board, holding the board's rule.
const { BOARDS } = await import("../src/pagesContent/records/boards.ts");

test("every Records board has its own panel, titled with the board's name", () => {
  assert.deepEqual(
    HELP_PANEL_KEYS.filter((k) => k.startsWith("records.")),
    BOARDS.map((b) => b.panel)
  );
  for (const b of BOARDS) {
    for (const year of [2010, 2026, 2027]) assert.equal(getPanel(b.panel, ctx(year)).title, b.title, b.slug);
  }
});

test("each Records panel states its board's rule", () => {
  const p = (key, year = 2026) => getPanel(`records.${key}`, ctx(year));
  // Score boards: without foul points from 2016, the full score before.
  assert.equal(has(p("high_score"), "foul points"), true);
  assert.equal(has(p("high_score", 2010), "full score"), true);
  assert.equal(has(p("high_score", 2010), "foul points"), false);
  assert.equal(has(p("high_score"), "Each match appears once"), true);
  assert.equal(has(p("losing_score"), "fouls included"), true);
  for (const key of ["high_auto_score", "high_teleop_score", "high_endgame_score"]) {
    assert.equal(has(p(key), "score breakdown"), true, key);
  }
  // Ties are ordered on every board.
  for (const b of BOARDS) {
    if (["best_team_by_region", "strongest_countries", "districts_vs_regionals"].includes(b.key)) continue;
    assert.equal(/\*\*Ties\.\*\*/.test(text(p(b.key))), true, b.key);
  }
  // Disqualified and placeholder teams.
  for (const key of ["upsets", "blowouts", "closest_playoff"]) {
    assert.equal(has(p(key), "disqualified"), true, key);
    assert.equal(has(p(key), "9970 to 9999"), true, key);
  }
  assert.equal(has(p("closest_playoff"), "margin of 0"), true);
  // Team boards: the 12-match minimum; Best records asks 100 on All time.
  for (const key of ["best_records", "win_rate_vs_expected", "win_streaks", "most_matches", "epa_leaders", "most_improved"]) {
    assert.equal(has(p(key), "12 matches"), true, key);
  }
  assert.equal(has(p("best_records"), "100 matches"), true);
  assert.equal(has(p("win_rate_vs_expected"), "top quarter"), true);
  assert.equal(has(p("win_streaks"), "running"), true);
  assert.equal(has(p("most_improved"), "one and a half times"), true);
  assert.equal(has(p("unpredictable_events"), "50 completed matches"), true);
  assert.equal(has(p("strongest_countries"), "8 best teams"), true);
  assert.equal(has(p("districts_vs_regionals"), "Regional teams"), true);
  // Offseason events count only when asked for, on the boards that offer it.
  assert.equal(has(p("high_score"), "Offseason"), true);
  assert.equal(has(p("epa_leaders"), "no Offseason choice"), true);
  // EPA leaders names the season's bonus ranking points from 2016.
  assert.equal(has(fillSeason(p("epa_leaders"), RP_2026), "Energized RP"), true);
  assert.equal(has(p("epa_leaders", 2010), "{RP names}"), false);
});
