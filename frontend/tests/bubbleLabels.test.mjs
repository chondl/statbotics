import assert from "node:assert/strict";
import { test } from "node:test";

import { placeLabels } from "../src/components/Figures/bubbleLabels.ts";

const plot = { x: 0, y: 0, width: 400, height: 300 };
const PAD = 5;
const R = 5;
// A label as the chart draws it: a 24 by 12 text in its padding, centered 15 above the dot.
const label = (x, y) => ({
  dot: { x, y, r: R },
  above: { x: x - 17, y: y - 26, width: 34, height: 22 },
  pad: PAD,
});
const place = (labels, others = []) =>
  placeLabels(labels, [...labels.map((l) => l.dot), ...others.map(([x, y]) => ({ x, y, r: R }))], plot);
const side = (l, box) => {
  if (!box) return "none";
  const dx = box.x + box.width / 2 - l.dot.x;
  const dy = box.y + box.height / 2 - l.dot.y;
  if (Math.abs(dx) > Math.abs(dy)) return dx > 0 ? "right" : "left";
  return dy > 0 ? "below" : "above";
};
const sides = (labels, others) => place(labels, others).map((b, i) => side(labels[i], b));

test("a label with room stays exactly where the chart put it", () => {
  const labels = [label(100, 100), label(200, 100)];
  assert.deepEqual(place(labels), labels.map((l) => l.above));
});

test("two dots almost on one spot are both labelled (9470 and 1678 in NorCal, 2026)", () => {
  assert.deepEqual(sides([label(200, 100), label(200.5, 98)]), ["above", "below"]);
});

test("the text below starts 4 pixels under the dot", () => {
  const box = place([label(200, 100), label(200, 100)])[1];
  assert.equal(box.y + PAD, 100 + R + 4);
});

test("a third goes right, a fourth left, and a fifth has no place", () => {
  assert.deepEqual(sides(Array.from({ length: 5 }, () => label(200, 100))), [
    "above",
    "below",
    "right",
    "left",
    "none",
  ]);
});

test("a moved label covers no other team's dot", () => {
  assert.deepEqual(sides([label(200, 100), label(200, 100)], [[204, 116]]), ["above", "right"]);
});

test("a moved label is not written where it reads as the number of the dot under it", () => {
  assert.deepEqual(sides([label(200, 100), label(200, 100)], [[200, 128]]), ["above", "right"]);
});

test("a moved label stays inside the chart", () => {
  assert.deepEqual(sides([label(200, 290), label(200, 290)]), ["above", "right"]);
  assert.deepEqual(sides([label(390, 290), label(390, 290)]), ["above", "left"]);
});

test("a moved label takes no later team's place above its dot", () => {
  const labels = [label(200, 100), label(200, 100), label(200, 140)];
  assert.deepEqual(sides(labels), ["above", "right", "above"]);
});
