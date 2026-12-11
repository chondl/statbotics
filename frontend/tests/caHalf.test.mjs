import assert from "node:assert/strict";
import { test } from "node:test";

import {
  CA_DISTRICT_FIRST_YEAR,
  CA_HALF_NOTE,
  caHalfLabel,
  caHalfNote,
  isCaHalf,
  matchesDistrict,
} from "../src/components/caHalf.ts";

const rows = [
  { team: 254, district: "ca", ca_half: "norcal" },
  { team: 4414, district: "ca", ca_half: "socal" },
  { team: 9999, district: "ca", ca_half: null }, // registered after the table was made
  { team: 8888, district: "ca" }, // a file written before the round: key absent
  { team: 1678, district: "ca", ca_half: "norcal" },
  { team: 6800, district: "fit", ca_half: null },
  { team: 1, district: null },
];

test("NorCal and SoCal keep California district rows of that half", () => {
  assert.deepEqual(
    rows.filter((r) => matchesDistrict(r, "norcal")).map((r) => r.team),
    [254, 1678]
  );
  assert.deepEqual(
    rows.filter((r) => matchesDistrict(r, "socal")).map((r) => r.team),
    [4414]
  );
});

test("a half needs the California district too", () => {
  assert.equal(matchesDistrict({ district: "fit", ca_half: "norcal" }, "norcal"), false);
});

test("California keeps both halves and unplaced teams", () => {
  assert.deepEqual(
    rows.filter((r) => matchesDistrict(r, "ca")).map((r) => r.team),
    [254, 4414, 9999, 8888, 1678]
  );
});

test("Regionals means no district; other districts compare as before", () => {
  assert.deepEqual(
    rows.filter((r) => matchesDistrict(r, "regionals")).map((r) => r.team),
    [1]
  );
  assert.deepEqual(
    rows.filter((r) => matchesDistrict(r, "fit")).map((r) => r.team),
    [6800]
  );
});

test("before 2026, California and its halves carry the one-line note", () => {
  assert.equal(CA_DISTRICT_FIRST_YEAR, 2026);
  for (const d of ["ca", "norcal", "socal"]) {
    assert.equal(caHalfNote(d, 2025), CA_HALF_NOTE);
    assert.equal(caHalfNote(d, 2019), CA_HALF_NOTE);
    assert.equal(caHalfNote(d, 2026), null);
    assert.equal(caHalfNote(d, 2027), null);
  }
  assert.equal(caHalfNote("fim", 2019), null);
  assert.equal(caHalfNote("", 2019), null);
  assert.equal(caHalfNote(undefined, 2019), null);
  assert.equal(
    CA_HALF_NOTE,
    "California became a district in 2026. For 2025 and earlier, choose California in the State filter."
  );
});

test("labels and the half test", () => {
  assert.equal(caHalfLabel("norcal"), "NorCal");
  assert.equal(caHalfLabel("socal"), "SoCal");
  assert.equal(caHalfLabel(null), null);
  assert.equal(caHalfLabel("other"), null);
  assert.equal(isCaHalf("norcal"), true);
  assert.equal(isCaHalf("ca"), false);
});
