// R4.8: the Matches page's old addresses open the Highest scores board of the Records page,
// one case per row of the design's redirect table, with and without filters.
import assert from "node:assert/strict";
import { test } from "node:test";

import { recordsRedirect } from "../src/pagesContent/matches/recordsRedirect.ts";

const CURR = 2027;
const go = (search, hash = "") => recordsRedirect({ search, hash }, CURR);

test("the Noteworthy tab, any year: the Highest scores board with the same year", () => {
  assert.equal(go("?year=2026", "#noteworthy"), "/records/highest-scores?year=2026");
  assert.equal(go("?year=2027", "#noteworthy"), "/records/highest-scores?year=2027");
  assert.equal(go("?year=2010", "#noteworthy"), "/records/highest-scores?year=2010");
  // No year in the address: the Records page takes the site's selected year, as the tab did.
  assert.equal(go("", "#noteworthy"), "/records/highest-scores");
});

test("the Noteworthy tab with filters: the same filters, under the Records page's names", () => {
  assert.equal(
    go("?year=2026&week=3", "#noteworthy"),
    "/records/highest-scores?year=2026&week=3"
  );
  assert.equal(
    go("?year=2026&week=3&country=USA&state=MI&district=fim&playoff=elim", "#noteworthy"),
    "/records/highest-scores?year=2026&week=3&country=USA&state=MI&district=fim&playoff=elim"
  );
  // Parameters the Records page does not take are dropped; order follows the Records page.
  assert.equal(
    go("?district=norcal&sortMatches=max_epa&year=2025", "#noteworthy"),
    "/records/highest-scores?year=2025&district=norcal"
  );
  // Percent-encoded values stay as they were.
  assert.equal(
    go("?year=2026&country=Chinese%20Taipei", "#noteworthy"),
    "/records/highest-scores?year=2026&country=Chinese+Taipei"
  );
});

test("the Matches page of a past season: the Highest scores board for that year", () => {
  assert.equal(go("?year=2025"), "/records/highest-scores?year=2025");
  assert.equal(go("?year=2002"), "/records/highest-scores?year=2002");
  // A past season's address with another tab named still has no tab left.
  assert.equal(go("?year=2025", "#upcoming"), "/records/highest-scores?year=2025");
});

test("the Matches page of a past season with filters keeps them", () => {
  assert.equal(
    go("?year=2025&week=2&state=CA"),
    "/records/highest-scores?year=2025&week=2&state=CA"
  );
});

test("the Matches page of the current season, or with no year, stays", () => {
  assert.equal(go(""), null);
  assert.equal(go("?year=2027"), null);
  assert.equal(go("?year=2027&state=CA"), null);
  assert.equal(go("?year=2027", "#upcoming"), null);
  assert.equal(go("", "#upcoming"), null);
  // A year that is not a season is no past season.
  assert.equal(go("?year=abc"), null);
  assert.equal(go("?year=2030"), null);
});
