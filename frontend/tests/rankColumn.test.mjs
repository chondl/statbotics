import assert from "node:assert/strict";
import { test } from "node:test";

import {
  POSITION_TITLE,
  csvRows,
  positionMap,
  positions,
  searchRows,
} from "../src/components/Table/rankColumn.ts";

test("competition ranking: ties share a number and skip the next", () => {
  // Values in the order shown (sorted high to low on the displayed value).
  const values = [];
  for (let i = 0; i < 45; i++) values.push(100 - i); // positions 1..45
  values.push(50, 40, 40, 30, 20); // 46, 47, 47, 49, 50
  const p = positions(values, true);
  assert.deepEqual(p.slice(44), [45, 46, 47, 47, 49, 50]);
});

test("the fifth page of ten shows 41 to 50", () => {
  const values = Array.from({ length: 100 }, (_, i) => 1000 - i);
  const page5 = positions(values, true).slice(40, 50);
  assert.deepEqual(page5, [41, 42, 43, 44, 45, 46, 47, 48, 49, 50]);
});

test("low to high counts from the lowest", () => {
  assert.deepEqual(positions([1.5, 2.25, 2.25, 9], true), [1, 2, 2, 4]);
});

test("with no sort, the table's own order counts 1, 2, 3 even on equal values", () => {
  assert.deepEqual(positions([5, 5, 5], false), [1, 2, 3]);
});

test("strings tie on equal displayed text", () => {
  assert.deepEqual(positions(["N/A", "N/A", "x"], true), [1, 1, 3]);
});

test("search narrows the rows but does not renumber", () => {
  const rows = [
    { num: 254, team: "The Cheesy Poofs" },
    { num: 6238, team: "Popcorn Penguins" },
    { num: 1678, team: "Citrus Circuits" },
    { num: 9999, team: "Penguin Two" },
  ];
  const map = positionMap(rows, positions([10, 9, 9, 3], true));
  const shown = searchRows(rows, ["num", "team"], "penguin");
  assert.deepEqual(
    shown.map((r) => [r.num, map.get(r)]),
    [
      [6238, 2],
      [9999, 4],
    ]
  );
});

test("search matches number or name, case ignored; empty search keeps all", () => {
  const rows = [
    { num: 254, team: "Poofs" },
    { num: 2540, team: "Other" },
    { num: 1, team: "X" },
  ];
  assert.equal(searchRows(rows, ["num", "team"], "").length, 3);
  assert.deepEqual(
    searchRows(rows, ["num", "team"], "254").map((r) => r.num),
    [254, 2540]
  );
  assert.deepEqual(
    searchRows(rows, ["num", "team"], "POOF").map((r) => r.num),
    [254]
  );
});

test("CSV starts with # and lists every shown row in the order shown", () => {
  const sortedFull = [
    { num: 3, v: 30 },
    { num: 1, v: 20 },
    { num: 2, v: 20 },
    { num: 4, v: 10 },
  ];
  const map = positionMap(sortedFull, positions([30, 20, 20, 10], true));
  const shown = sortedFull.filter((r) => r.num !== 1);
  const out = csvRows(shown, (r) => map.get(r));
  assert.deepEqual(out, [
    { "#": 1, num: 3, v: 30 },
    { "#": 2, num: 2, v: 20 },
    { "#": 4, num: 4, v: 10 },
  ]);
  assert.equal(Object.keys(out[0])[0], "#");
});

test("the heading's pointer text", () => {
  assert.equal(POSITION_TITLE, "Position in this list as sorted and filtered");
});
