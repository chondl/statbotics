import assert from "node:assert/strict";
import { test } from "node:test";

import { teamPartStart } from "../src/api/core/teamParts.ts";
import {
  DARK_TILE,
  PLACEHOLDER_TILE,
  SHOW_TEAM_ICONS_KEY,
  iconEntry,
  iconPartPath,
  iconTile,
  showTeamIcons,
  teamOfOption,
} from "../src/components/teamIconLookup.ts";

const part = {
  year: 2026,
  start: 4000,
  teams: {
    4414: { icon: "data:image/webp;base64,AAAA", white: true },
    4415: { icon: "data:image/webp;base64,BBBB", white: false },
  },
};

test("an icon file holds a team's icon and white flag; no key means the placeholder", () => {
  assert.deepEqual(iconEntry(part, 4414), { icon: "data:image/webp;base64,AAAA", white: true });
  assert.deepEqual(iconEntry(part, 4415), { icon: "data:image/webp;base64,BBBB", white: false });
  assert.equal(iconEntry(part, 4416), null);
  assert.equal(iconEntry(null, 4414), null);
  assert.equal(iconEntry({ year: 2026, start: 0 }, 1), null);
});

test("a second robot is keyed by its packed id in the part of its base team", () => {
  // 604B is packed as 604 + 65536 * n by the backend; the part follows num % 65536.
  const packed = 604 + 65536;
  assert.equal(teamPartStart(packed), 0);
  const p = { year: 2026, start: 0, teams: { [packed]: { icon: "data:x", white: false } } };
  assert.deepEqual(iconEntry(p, packed), { icon: "data:x", white: false });
});

test("icon files sit at fixed paths per season and part", () => {
  assert.equal(iconPartPath(2026, 4000), "icons/2026/4000");
});

test("tiles: dark behind white icons, light gray placeholder", () => {
  assert.equal(DARK_TILE, "#4b5563");
  assert.equal(iconTile({ icon: "data:x", white: true }), DARK_TILE);
  assert.equal(iconTile({ icon: "data:x", white: false }), null);
  assert.equal(iconTile(null), PLACEHOLDER_TILE);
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
