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
import { teamPartStart } from "../src/api/core/teamParts.ts";
import { cropRect, iconCell, makeCrop, makeIconImages } from "../src/components/teamIconLookup.ts";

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

// Fixture sheets in the contract's format (interfaces 3.1): for each team part, the
// standouts with an icon take slots in order, filling rows of `cols` cells left to right.
// The fake sheet image is the grid of team numbers its cells show; the fake crop reads the
// cell at (sx, sy), so a wrong rectangle shows up as a wrong team.
const SIZE = 40;
const COLS = 8; // fewer than the 32 the backend writes, so parts need several rows
const standouts = selectStandouts(points, 150);
const iconless = new Set(standouts.filter((_, i) => i % 7 === 3));
function fixtureSheets() {
  const indexes = new Map();
  const grids = new Map();
  for (const start of new Set(standouts.map(teamPartStart))) {
    const members = standouts
      .filter((t) => teamPartStart(t) === start && !iconless.has(t))
      .sort((a, b) => a - b);
    const sheet = `icon_sheets/2026/${start}.${String(start).padStart(12, "0")}`;
    const teams = {};
    members.forEach((t, slot) => (teams[String(t)] = [slot, t % 2]));
    indexes.set(start, { year: 2026, start, size: SIZE, cols: COLS, sheet, teams });
    const grid = [];
    for (let i = 0; i < members.length; i += COLS) grid.push(members.slice(i, i + COLS));
    grids.set(sheet, grid);
  }
  return { indexes, grids };
}

test("cropped cells per team", () => {
  const { indexes, grids } = fixtureSheets();
  for (const team of standouts) {
    const index = indexes.get(teamPartStart(team));
    const cell = iconCell(index, team);
    if (iconless.has(team)) {
      assert.equal(cell, null);
      continue;
    }
    const r = cropRect(cell);
    assert.equal(r.sw, SIZE);
    assert.equal(r.sh, SIZE);
    assert.equal(grids.get(index.sheet)[r.sy / SIZE][r.sx / SIZE], team);
  }
  assert.ok(grids.get(indexes.get(0).sheet).length >= 1);
  // Some part needs a second row, so the row arithmetic is exercised.
  assert.ok([...grids.values()].some((g) => g.length > 1));
});

function fakeImages({ failSheets = new Set(), indexes, grids }) {
  const log = { indexReads: [], sheetReads: [], decodes: 0, crops: [], released: [] };
  let clock = 1000;
  const images = makeIconImages({
    loadIndex: async (year, start) => {
      log.indexReads.push(`${year}/${start}`);
      return indexes.get(start) ?? null;
    },
    partStart: teamPartStart,
    readSheet: async (sheet) => {
      log.sheetReads.push(sheet);
      return failSheets.has(sheet) ? null : { sheet };
    },
    decode: async (blob) => {
      log.decodes += 1;
      return grids.get(blob.sheet);
    },
    crop: async (grid, r) => {
      const team = grid[r.sy / r.sh][r.sx / r.sw];
      log.crops.push(team);
      return `blob:${team}`;
    },
    release: (grid) => log.released.push(grid),
    now: () => clock,
    retryMs: 30_000,
  });
  return { images, log, advance: (ms) => (clock += ms) };
}

test("each sheet is read and decoded once, each cell cropped once, for the visit", async () => {
  const { indexes, grids } = fixtureSheets();
  const { images, log } = fakeImages({ indexes, grids });
  const urls = await images.urls(2026, standouts);
  const withIcon = standouts.filter((t) => !iconless.has(t));
  assert.equal(urls.size, withIcon.length);
  for (const t of withIcon) assert.equal(urls.get(t), `blob:${t}`);
  for (const t of iconless) assert.equal(urls.has(t), false);
  assert.equal(log.sheetReads.length, grids.size);
  assert.equal(log.decodes, grids.size);
  assert.equal(log.crops.length, withIcon.length);

  // Asking again (a zoom, a redraw) reads, decodes and crops nothing more.
  const again = await images.urls(2026, standouts.slice(0, 10));
  assert.equal(log.sheetReads.length, grids.size);
  assert.equal(log.crops.length, withIcon.length);
  assert.deepEqual(
    [...again.keys()].sort(),
    standouts.slice(0, 10).filter((t) => !iconless.has(t)).sort()
  );
});

test("a decoded sheet is released once no crop of it is pending, and decoded again for a later crop", async () => {
  const { indexes, grids } = fixtureSheets();
  const { images, log } = fakeImages({ indexes, grids });
  const withIcon = standouts.filter((t) => !iconless.has(t));
  const [first, ...rest] = withIcon;
  await images.urls(2026, rest);
  const usedSheets = new Set(rest.map((t) => indexes.get(teamPartStart(t)).sheet));
  assert.equal(log.released.length, usedSheets.size);
  assert.equal(new Set(log.released).size, usedSheets.size);
  // A cell not cropped yet reads its sheet again (the browser's cache holds the image).
  const reads = log.sheetReads.length;
  const urls = await images.urls(2026, [first]);
  assert.equal(urls.get(first), `blob:${first}`);
  assert.equal(log.sheetReads.length, reads + 1);
  assert.equal(log.released.length, usedSheets.size + 1);
});

test("a cell is cropped on a canvas when the browser has no OffscreenCanvas", async () => {
  const drawn = [];
  const ctx = { drawImage: (...args) => drawn.push(args) };
  const canvas = {
    width: 0,
    height: 0,
    getContext: () => ctx,
    toBlob: (cb, type) => cb({ type }),
  };
  const created = [];
  const crop = makeCrop({
    document: { createElement: (tag) => (created.push(tag), canvas) },
    createObjectURL: (blob) => `blob:${blob.type}`,
  });
  const sheet = { sheet: 1 };
  assert.equal(await crop(sheet, { sx: 40, sy: 80, sw: 40, sh: 40 }), "blob:image/png");
  assert.deepEqual(created, ["canvas"]);
  assert.equal(canvas.width, 40);
  assert.equal(canvas.height, 40);
  assert.deepEqual(drawn, [[sheet, 40, 80, 40, 40, 0, 0, 40, 40]]);
  // With OffscreenCanvas, no element is made.
  class Off {
    constructor(w, h) {
      this.size = [w, h];
    }
    getContext() {
      return ctx;
    }
    async convertToBlob({ type }) {
      return { type: `${type}:${this.size}` };
    }
  }
  const off = makeCrop({ OffscreenCanvas: Off, document: null, createObjectURL: (b) => b.type });
  assert.equal(await off(sheet, { sx: 0, sy: 0, sw: 40, sh: 40 }), "image/png:40,40");
  // A canvas that gives no image is an error the caller turns into no icon.
  const empty = makeCrop({
    document: { createElement: () => ({ ...canvas, toBlob: (cb) => cb(null) }) },
    createObjectURL: () => "never",
  });
  await assert.rejects(empty(sheet, { sx: 0, sy: 0, sw: 40, sh: 40 }));
});

test("a sheet that cannot be read gives no icons, and is read again after the retry interval", async () => {
  const { indexes, grids } = fixtureSheets();
  const failing = indexes.get(teamPartStart(standouts[0])).sheet;
  const { images, log, advance } = fakeImages({ failSheets: new Set([failing]), indexes, grids });
  const first = await images.urls(2026, standouts);
  const onFailing = standouts.filter(
    (t) => !iconless.has(t) && indexes.get(teamPartStart(t)).sheet === failing
  );
  assert.ok(onFailing.length > 0);
  for (const t of onFailing) assert.equal(first.has(t), false);
  const readsOfFailing = () => log.sheetReads.filter((s) => s === failing).length;
  assert.equal(readsOfFailing(), 1);
  await images.urls(2026, onFailing);
  assert.equal(readsOfFailing(), 1, "a failure stands for the retry interval");
  advance(30_000);
  await images.urls(2026, onFailing);
  assert.equal(readsOfFailing(), 2);
});

test("a missing sheet index gives no icons and no sheet read", async () => {
  const { images, log } = fakeImages({ indexes: new Map(), grids: new Map() });
  const urls = await images.urls(2026, [254, 1678]);
  assert.equal(urls.size, 0);
  assert.deepEqual(log.sheetReads, []);
});
