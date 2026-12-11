import assert from "node:assert/strict";
import { test } from "node:test";

import {
  RP_KEY,
  epaColorLevel,
  isRPColumn,
  rpColorLevel,
} from "../src/components/Table/colorLevels.ts";

const STATS = { p99: 300, p90: 200, p75: 120, p25: 40 };

test("cells are colored by the season's percentiles", () => {
  assert.equal(epaColorLevel(10, STATS), 0);
  assert.equal(epaColorLevel(40, STATS), 1);
  assert.equal(epaColorLevel(150, STATS), 2);
  assert.equal(epaColorLevel(250, STATS), 3);
  assert.equal(epaColorLevel(300, STATS), 4);
  // Three teams together: three times the cutoffs.
  assert.equal(epaColorLevel(650, STATS, 3), 3);
  assert.equal(epaColorLevel(50, STATS, 1, true), 0);
});

test("a column the season has no percentiles for is left without color, not drawn as the top 1%", () => {
  // 2026 Total Fuel, Teleop Fuel and Total Tower: -1.6 was drawn blue.
  assert.equal(epaColorLevel(-1.6, undefined), null);
  assert.equal(epaColorLevel(-1.6, null), null);
  assert.equal(epaColorLevel(-1.6, {}), null);
});

test("RP columns use fixed cutoffs, and the key's RP line says exactly those cutoffs", () => {
  assert.ok(isRPColumn("rp_2_epa"));
  assert.ok(!isRPColumn("total_points"));
  assert.deepEqual([0.49, 0.5, 0.74, 0.75, 1, 1.01].map(rpColorLevel), [1, 2, 2, 3, 3, 4]);
  // Each key entry's lower bound gets its level.
  for (const { level, text } of RP_KEY) {
    const m = text.match(/^(?:([\d.]+) - |> )?([\d.]+)?/);
    const lower = text.startsWith("<") ? 0 : text.startsWith(">") ? 1.0001 : Number(m[1]);
    assert.equal(rpColorLevel(lower), level, text);
  }
});
