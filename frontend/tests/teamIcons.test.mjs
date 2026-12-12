import assert from "node:assert/strict";
import { test } from "node:test";

import { teamPartStart } from "../src/api/core/teamParts.ts";
import {
  DARK_TILE,
  PLACEHOLDER_TILE,
  SHOW_TEAM_ICONS_KEY,
  cellStyle,
  iconCell,
  iconTile,
  makeSheetProbes,
  showTeamIcons,
  teamOfOption,
} from "../src/components/teamIconLookup.ts";

// A sheet index in the contract's format (interfaces 3.1): 32 columns of 40 px cells.
const packed = 604 + 65536; // 604B, packed by the backend as 604 + 65536 * n
const index = {
  year: 2027,
  start: 0,
  size: 40,
  cols: 32,
  sheet: "icon_sheets/2027/0.3f9a0c1b2d4e",
  teams: { 254: [0, 0], 1678: [33, 1], [packed]: [2, 0] },
};
const SHEET_URL = "https://data.example/icon_sheets/2027/0.3f9a0c1b2d4e.webp";

test("a team's cell and its CSS", () => {
  // Slot 0: the top-left cell.
  assert.deepEqual(iconCell(index, 254), {
    sheet: "icon_sheets/2027/0.3f9a0c1b2d4e",
    col: 0,
    row: 0,
    cols: 32,
    size: 40,
    white: false,
  });
  // Slot 33: column 1 of row 1, drawn white.
  const c33 = iconCell(index, 1678);
  assert.deepEqual([c33.col, c33.row, c33.white], [1, 1, true]);
  // A second robot is keyed by its packed id in the index of its base team's part.
  assert.equal(teamPartStart(packed), 0);
  assert.deepEqual([iconCell(index, packed).col, iconCell(index, packed).row], [2, 0]);
  // No entry, or no index: the placeholder.
  assert.equal(iconCell(index, 9999), null);
  assert.equal(iconCell(null, 254), null);
  assert.equal(iconCell(undefined, 254), null);

  const cell0 = iconCell(index, 254);
  assert.deepEqual(cellStyle(cell0, SHEET_URL, 16), {
    backgroundImage: `url("${SHEET_URL}")`,
    backgroundSize: "512px auto",
    backgroundPosition: "0px 0px",
  });
  assert.deepEqual(cellStyle(c33, SHEET_URL, 20), {
    backgroundImage: `url("${SHEET_URL}")`,
    backgroundSize: "640px auto",
    backgroundPosition: "-20px -20px",
  });
  assert.deepEqual(cellStyle(c33, SHEET_URL, 40), {
    backgroundImage: `url("${SHEET_URL}")`,
    backgroundSize: "1280px auto",
    backgroundPosition: "-40px -40px",
  });
  assert.equal(cellStyle(iconCell(index, packed), SHEET_URL, 16).backgroundPosition, "-32px 0px");
});

test("a malformed entry is the placeholder, never a wrong cell", () => {
  const bad = { ...index, teams: { 1: [-1, 0], 2: ["3", 0], 3: [1.5, 0], 4: null, 5: [4] } };
  for (const team of [1, 2, 3, 4]) assert.equal(iconCell(bad, team), null, `team ${team}`);
  // A missing white flag draws without the dark tile.
  assert.equal(iconCell(bad, 5).white, false);
  assert.equal(iconCell({ ...index, teams: undefined }, 254), null);
  assert.equal(iconCell({ ...index, cols: 0 }, 254), null);
});

test("tiles: dark behind white icons, light gray placeholder", () => {
  assert.equal(DARK_TILE, "#4b5563");
  assert.equal(iconTile(iconCell(index, 1678)), DARK_TILE);
  assert.equal(iconTile(iconCell(index, 254)), null);
  assert.equal(iconTile(null), PLACEHOLDER_TILE);
  // A sheet image that failed to load shows the placeholder, whatever the icon's kind.
  assert.equal(iconTile(iconCell(index, 1678), true), PLACEHOLDER_TILE);
  assert.equal(iconTile(iconCell(index, 254), true), PLACEHOLDER_TILE);
  assert.equal(iconTile(iconCell(index, 254), false), null);
});

test("search options name their team; events have none", () => {
  assert.equal(teamOfOption("/team/254"), 254);
  assert.equal(teamOfOption("/team/66140"), 66140);
  assert.equal(teamOfOption("/event/2026cafr"), null);
  assert.equal(teamOfOption("6238"), 6238);
  assert.equal(teamOfOption(1678), 1678);
  assert.equal(teamOfOption(undefined), null);
});

test("Show team icons: on unless the stored value is false", () => {
  assert.equal(SHOW_TEAM_ICONS_KEY, "statbotics.showTeamIcons.v1");
  assert.equal(showTeamIcons(true), true);
  assert.equal(showTeamIcons(false), false);
  assert.equal(showTeamIcons(undefined), true);
  assert.equal(showTeamIcons("false"), true);
  assert.equal(showTeamIcons(null), true);
});

function probeWorld(answers) {
  const asked = [];
  let clock = 1000;
  const pending = [];
  const probes = makeSheetProbes({
    probe: (url) => {
      asked.push(url);
      return new Promise((r) => pending.push(() => r(answers(url))));
    },
    now: () => clock,
    retryMs: 30_000,
  });
  const answerAll = async () => {
    while (pending.length) pending.shift()();
    await new Promise((r) => setImmediate(r));
  };
  return { probes, asked, answerAll, advance: (ms) => (clock += ms) };
}

test("one probe per sheet address, however many icons ask; icons hear the result", async () => {
  const { probes, asked, answerAll } = probeWorld(() => true);
  let heard = 0;
  const off = probes.subscribe(() => (heard += 1));
  assert.equal(probes.state(SHEET_URL), undefined);
  for (let i = 0; i < 100; i++) probes.ensure(SHEET_URL);
  assert.equal(probes.state(SHEET_URL), "loading");
  assert.deepEqual(asked, [SHEET_URL]);
  await answerAll();
  assert.equal(probes.state(SHEET_URL), "loaded");
  assert.ok(heard >= 1);
  probes.ensure(SHEET_URL);
  assert.deepEqual(asked, [SHEET_URL]);
  off();
});

test("a sheet image that fails to load is failed for the retry interval, then probed again", async () => {
  const { probes, asked, answerAll, advance } = probeWorld(() => false);
  probes.ensure(SHEET_URL);
  await answerAll();
  assert.equal(probes.state(SHEET_URL), "failed");
  probes.ensure(SHEET_URL);
  assert.equal(asked.length, 1);
  advance(30_000);
  probes.ensure(SHEET_URL);
  assert.equal(asked.length, 2);
  // A probe that throws is a failure too.
  const t = makeSheetProbes({ probe: () => Promise.reject(new Error("offline")), now: () => 0, retryMs: 1 });
  t.ensure(SHEET_URL);
  await new Promise((r) => setImmediate(r));
  assert.equal(t.state(SHEET_URL), "failed");
});
