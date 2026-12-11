import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  ICON_SIZE_CONSTANT,
  STANDOUT_LIMIT_COMPUTER,
  STANDOUT_LIMIT_PHONE,
  drawOrder,
  hoverTransform,
  iconSizes,
  inView,
  isPhoneWidth,
  selectStandouts,
  standoutLimit,
} from "../src/components/Figures/bubbleIcons.ts";

// Every 2026 team as the mirror publishes it (tests/fixtures/make_fixtures.py).
const fixture = JSON.parse(
  readFileSync(new URL("./fixtures/team-years-2026.json", import.meta.url), "utf8")
);
// The Teams chart's defaults: teams that have played, across Teleop, up Auto + Endgame.
const points = fixture.rows
  .filter(([, , , , count]) => count > 0)
  .map(([team, auto, teleop, endgame]) => ({ team, x: teleop, y: auto + endgame }));

const topBy = (pts, key, k) =>
  [...pts]
    .sort((a, b) => b[key] - a[key] || a.team - b.team)
    .slice(0, k)
    .map((p) => p.team);

test("the recorded season has 3,666 teams that played", () => {
  assert.equal(points.length, 3666);
});

test("limits: 150 on a computer, 40 on a phone (under 768 pixels)", () => {
  assert.equal(STANDOUT_LIMIT_COMPUTER, 150);
  assert.equal(STANDOUT_LIMIT_PHONE, 40);
  assert.equal(standoutLimit(1280), 150);
  assert.equal(standoutLimit(768), 150);
  assert.equal(standoutLimit(767), 40);
  assert.equal(isPhoneWidth(390), true);
});

for (const limit of [150, 40]) {
  test(`standouts (${limit}): the union of the top k on each axis, k raised to the limit`, () => {
    const chosen = selectStandouts(points, limit);
    assert.equal(chosen.length, limit);
    assert.equal(new Set(chosen).size, limit);
    // Some k makes the choice exactly top-k on X with top-k (or k-1) on Y.
    let found = false;
    for (let k = 1; k <= limit && !found; k++) {
      for (const ky of [k, k - 1]) {
        const union = new Set([...topBy(points, "x", k), ...topBy(points, "y", ky)]);
        if (union.size === limit && chosen.every((t) => union.has(t))) found = true;
      }
    }
    assert.ok(found, "not a union of top-k sets");
    // The strongest on either axis are always there.
    assert.ok(chosen.includes(topBy(points, "x", 1)[0]));
    assert.ok(chosen.includes(topBy(points, "y", 1)[0]));
  });
}

test("the phone's 40 are among the computer's 150", () => {
  const big = new Set(selectStandouts(points, 150));
  assert.ok(selectStandouts(points, 40).every((t) => big.has(t)));
});

test("fewer teams than the limit: every team is an icon", () => {
  const few = points.slice(0, 60);
  assert.equal(selectStandouts(few, 150).length, 60);
});

test("zooming in recounts over the teams in view", () => {
  const view = { xMin: 20, xMax: 40, yMin: 10, yMax: 30 };
  const shown = inView(points, view);
  assert.ok(shown.length > 150);
  assert.ok(shown.every((p) => p.x >= 20 && p.x <= 40 && p.y >= 10 && p.y <= 30));
  const chosen = selectStandouts(shown, 150);
  assert.equal(chosen.length, 150);
  const inside = new Set(shown.map((p) => p.team));
  assert.ok(chosen.every((t) => inside.has(t)));
  assert.equal(inView(points, null).length, points.length);
});

test("points without a number on an axis are never standouts", () => {
  const pts = [
    { team: 1, x: NaN, y: 100 },
    { team: 2, x: 5, y: 5 },
    { team: 3, x: undefined, y: 1 },
  ];
  assert.deepEqual(selectStandouts(pts, 150), [2]);
});

test("draw order: stronger teams on top (drawn last)", () => {
  const pts = [
    { team: 1, x: 10, y: 10 },
    { team: 2, x: 1, y: 1 },
    { team: 3, x: 30, y: 0 },
  ];
  assert.deepEqual(
    drawOrder(pts).map((p) => p.team),
    [2, 1, 3]
  );
});

test("icon sizes: constant without a Z column; area follows Z with one", () => {
  const pts = [
    { team: 1, x: 0, y: 0, z: 0 },
    { team: 2, x: 0, y: 0, z: 50 },
    { team: 3, x: 0, y: 0, z: 100 },
  ];
  const constant = iconSizes(pts, { phone: false, constantZ: true });
  assert.equal(ICON_SIZE_CONSTANT.computer, 20);
  assert.deepEqual([...constant.values()], [20, 20, 20]);
  const sized = iconSizes(pts, { phone: false, constantZ: false });
  assert.equal(sized.get(1), 12);
  assert.equal(sized.get(3), 32);
  // Area halfway between: sqrt((12^2 + 32^2) / 2), rounded.
  assert.equal(sized.get(2), Math.round(Math.sqrt((144 + 1024) / 2)));
  const phone = iconSizes(pts, { phone: true, constantZ: false });
  assert.equal(phone.get(1), 8);
  assert.equal(phone.get(3), 20);
  assert.equal(iconSizes(pts, { phone: true, constantZ: true }).get(2), ICON_SIZE_CONSTANT.phone);
});

test("an icon under the pointer grows around its point and keeps its own centering shift", () => {
  // The chart places a 20 px image at its point and centers it with translate(-10,-10).
  assert.equal(
    hoverTransform("translate(-10,-10)", 300, 120, 2),
    "translate(300,120) scale(2) translate(-300,-120) translate(-10,-10)"
  );
  // The image's corners after the transform: centered on (300,120), 40 px wide.
  const apply = ([x, y]) => [300 + 2 * (x - 10 - 300), 120 + 2 * (y - 10 - 120)];
  assert.deepEqual(apply([300, 120]), [280, 100]);
  assert.deepEqual(apply([320, 140]), [320, 140]);
  // An element with no transform of its own (the dark tile).
  assert.equal(hoverTransform("", 5, 6, 1.5), "translate(5,6) scale(1.5) translate(-5,-6)");
});
