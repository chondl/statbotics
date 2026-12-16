// Where the team page's Overview tab draws the robot photo (the design's section 1): a pure
// choice of the width class, the photo's address, whether its picture failed to load, and
// whether the match sections are drawn.
import assert from "node:assert/strict";
import { test } from "node:test";

import { teamPhotoLayout } from "../src/pagesContent/team/photoLayout.ts";

const ADDRESS = "https://i.imgur.com/abc.png";
const photo = (address, failed = false) => ({ address, failed });

test("wide: the box is beside the text before the photo arrives, after, and with no photo", () => {
  for (const matchesDrawn of [false, true]) {
    assert.deepEqual(teamPhotoLayout("wide", photo(null), matchesDrawn), {
      box: "top",
      picture: false,
    });
    assert.deepEqual(teamPhotoLayout("wide", photo(ADDRESS), matchesDrawn), {
      box: "top",
      picture: true,
    });
  }
});

test("wide: a picture that fails to load leaves the box empty", () => {
  assert.deepEqual(teamPhotoLayout("wide", photo(ADDRESS, true), true), {
    box: "top",
    picture: false,
  });
});

test("narrow: no box in the top block; the photo after the matches once both are there", () => {
  assert.deepEqual(teamPhotoLayout("narrow", photo(null), true), { box: null, picture: false });
  assert.deepEqual(teamPhotoLayout("narrow", photo(ADDRESS), false), { box: null, picture: false });
  assert.deepEqual(teamPhotoLayout("narrow", photo(ADDRESS), true), { box: "end", picture: true });
});

test("narrow: a picture that fails to load shows nothing", () => {
  assert.deepEqual(teamPhotoLayout("narrow", photo(ADDRESS, true), true), {
    box: null,
    picture: false,
  });
});
