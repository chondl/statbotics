import assert from "node:assert/strict";
import { test } from "node:test";

import { fadeEdges, scrollToShow, showTabRow, tabIndex, tabSlug } from "../src/pagesContent/shared/tabsLogic.ts";

const tabs = [
  { title: "Insights" },
  { title: "Qual Matches" },
  { title: "Playoff Matches", aliases: ["elim-matches"] },
  { title: "SOS" },
];

test("a hash selects a tab by its slug or an alias; the first tab otherwise", () => {
  assert.equal(tabSlug("Playoff Matches"), "playoff-matches");
  assert.equal(tabIndex(tabs, "qual-matches"), 1);
  assert.equal(tabIndex(tabs, "#playoff-matches"), 2);
  assert.equal(tabIndex(tabs, "elim-matches"), 2);
  assert.equal(tabIndex(tabs, "nothing"), 0);
  assert.equal(tabIndex(tabs, ""), 0);
  assert.equal(tabIndex(tabs, undefined), 0);
});

test("the row fades at an edge only where tabs are cut off", () => {
  assert.deepEqual(fadeEdges(0, 390, 390), { left: false, right: false });
  assert.deepEqual(fadeEdges(0, 700, 390), { left: false, right: true });
  assert.deepEqual(fadeEdges(100, 700, 390), { left: true, right: true });
  assert.deepEqual(fadeEdges(310, 700, 390), { left: true, right: false });
});

test("the selected tab scrolls into view, centered, only when cut off", () => {
  assert.equal(scrollToShow(10, 80, 0, 390), null);
  assert.equal(scrollToShow(500, 90, 0, 390), 350);
  assert.equal(scrollToShow(0, 90, 200, 390), 0);
});

test("a lone tab's row is hidden only where the page asks, and not while loading", () => {
  assert.equal(showTabRow(1, false, false), true);
  assert.equal(showTabRow(1, false, true), false);
  assert.equal(showTabRow(1, true, true), true);
  assert.equal(showTabRow(2, false, true), true);
  // A page whose tabs never change hides the row while loading too.
  assert.equal(showTabRow(1, true, "always"), false);
  assert.equal(showTabRow(2, true, "always"), true);
});
