// R4.8a: what the Matches page shows in place of its Upcoming list, in its three states.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  NONE_FIT_TEXT,
  NONE_SCHEDULED_LEAD,
  NONE_SCHEDULED_REST,
  matchesView,
} from "../src/pagesContent/matches/matchesPage.ts";

test("matches to show: the list", () => {
  assert.equal(matchesView({ loading: false, filtered: false, count: 3 }), "list");
  assert.equal(matchesView({ loading: false, filtered: true, count: 1 }), "list");
});

test("no match scheduled (the unfiltered list empty): the box describing the page", () => {
  assert.equal(matchesView({ loading: false, filtered: false, count: 0 }), "none-scheduled");
  assert.equal(NONE_SCHEDULED_LEAD, "No matches are scheduled right now.");
  assert.equal(
    NONE_SCHEDULED_REST,
    " During the season this page lists the next matches across all events, with predicted scores and each match's favorite. Past seasons' records are on the "
  );
});

test("a filter set and nothing fitting it: the line, not the box", () => {
  assert.equal(matchesView({ loading: false, filtered: true, count: 0 }), "none-fit");
  assert.equal(NONE_FIT_TEXT, "No matches fit these filters.");
});

test("while the read is out: loading", () => {
  assert.equal(matchesView({ loading: true, filtered: false, count: 0 }), "loading");
  assert.equal(matchesView({ loading: true, filtered: true, count: 0 }), "loading");
});
