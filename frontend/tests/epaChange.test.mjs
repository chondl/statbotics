import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  epaChange,
  epaChangeFor,
  eventEpaLine,
  formatEpaChange,
} from "../src/components/epaChange.ts";

const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/event-2026cancmp.json", import.meta.url), "utf8")
);
const tm = (team, key) =>
  fixture.team_matches.find((t) => t.team === team && t.match === `2026cancmp_${key}`);

test("EPA Change is the post-match EPA less the pre-match EPA", () => {
  // Playoff Match 4 (sf4m1): all six teams lost EPA (spec item 8).
  const six = [6036, 3501, 5940, 8, 841, 5026].map((t) => formatEpaChange(epaChange(tm(t, "sf4m1"))));
  assert.deepEqual(
    six.map((c) => c.text),
    ["−1.3", "−1.3", "−1.3", "−1.5", "−1.5", "−1.4"]
  );
  assert.ok(six.every((c) => c.trend === "down"));
  const qm13 = formatEpaChange(epaChange(tm(254, "qm13")));
  assert.deepEqual(qm13, { text: "+2.6", trend: "up" });
});

test("dash cases: not played, no rating, a fourth robot", () => {
  assert.equal(epaChange(undefined), null);
  assert.equal(epaChange(null), null);
  assert.equal(epaChange({ ...tm(254, "qm13"), post_epa: null }), null);
  assert.equal(epaChange({ ...tm(254, "qm13"), status: "Upcoming" }), null);
  assert.deepEqual(formatEpaChange(null), { text: "–", trend: null });
});

test("a match that did not move EPA shows 0.0", () => {
  const same = { ...tm(254, "qm13"), post_epa: 345.06 };
  assert.deepEqual(formatEpaChange(epaChange(same)), { text: "0.0", trend: "flat" });
  assert.deepEqual(formatEpaChange(0.04), { text: "0.0", trend: "flat" });
  assert.deepEqual(formatEpaChange(-0.04), { text: "0.0", trend: "flat" });
});

test("lookup by team and match key", () => {
  assert.equal(epaChangeFor(fixture.team_matches, 254, "2026cancmp_qm13"), epaChange(tm(254, "qm13")));
  assert.equal(epaChangeFor(fixture.team_matches, 9999, "2026cancmp_qm13"), null);
  assert.equal(epaChangeFor(undefined, 254, "2026cancmp_qm13"), null);
});

test("the event block's EPA line: start, end and change", () => {
  const te = fixture.team_events.find((t) => t.team === 254);
  assert.deepEqual(eventEpaLine(te), { start: "331.7", end: "343.4", change: { text: "+11.7", trend: "up" } });
  assert.equal(eventEpaLine({ ...te, epa: { ...te.epa, stats: undefined } }), null);
  assert.equal(eventEpaLine(undefined), null);
});
