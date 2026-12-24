// The fixtures and the two fake addresses themselves, over plain HTTP with no browser: the
// live set, validators, the three states, and the site's rewrites and headers.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { headersFor } from "../cloudflareHeaders.mjs";
import { DATA_ORIGIN, OUT_DIR, SITE_ORIGIN, suite } from "./suite.mjs";

const S = await suite();
const get = (url, headers = {}) => fetch(url, { headers, redirect: "manual" });

test("fixtures: live copies exist for exactly the live set, byte-identical to the versioned file", () => {
  const liveKeys = (state) =>
    [...S.fx.states[state].objects.keys()].filter((k) => k.startsWith("live/")).sort();
  const parts = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000].map(
    (s) => `live/team_years/2027.part=${s}.bin`
  );
  // Each live season's season figures file has a live copy at all times (the backend's
  // desired_live_copies): both 2026 (trailing) and 2027 before the close instant.
  const expected = [
    "live/event/2026ccc.bin",
    "live/event/2027aaa.bin",
    "live/season_figures/2026.bin",
    "live/season_figures/2027.bin",
    "live/team_years/2027.limit=100.metric=epa.bin",
    ...parts,
  ].sort();
  assert.deepEqual(liveKeys("A"), expected);
  assert.deepEqual(liveKeys("B"), expected);
  assert.deepEqual(
    liveKeys("closed"),
    expected.filter((k) => !k.startsWith("live/event/") && k !== "live/season_figures/2026.bin"),
    "after the trailing close instant no fixture event is unsettled and 2026 is past"
  );
  for (const state of ["A", "B"]) {
    for (const key of liveKeys(state)) {
      const path = key.slice("live/".length, -".bin".length);
      const versioned = S.fx.states[state].objects.get(`${S.fx.keyOf(state, path)}.bin`);
      assert.ok(
        versioned.body.equals(S.fx.states[state].objects.get(key).body),
        `${state} ${path}`
      );
    }
  }
});

test("fixtures: version B names a new key for every versioned and hist file, and 2026 is past when closed", () => {
  for (const path of [
    "event/2027aaa",
    "event/2027bbb",
    "event/2026ccc",
    "team/254",
    "team_years/2027",
    "event/2024casj",
    "team/254/2024",
  ]) {
    assert.notEqual(S.fx.keyOf("A", path), S.fx.keyOf("B", path), path);
  }
  assert.equal(S.fx.keyOf("closed", "event/2026ccc"), "hist/3/event/2026ccc");
  assert.equal(S.fx.states.closed.index.trailing_year, null);
});

test("fake data address: 200 with an ETag, 304 to If-None-Match, 404 kept 4 hours, CORS", async () => {
  S.data.use("A");
  const ok = await get(`${DATA_ORIGIN}/live/event/2027aaa.bin`, { Origin: SITE_ORIGIN });
  assert.equal(ok.status, 200);
  assert.equal(ok.headers.get("cache-control"), "public, max-age=14400");
  assert.equal(ok.headers.get("access-control-allow-origin"), "*");
  await ok.arrayBuffer();
  const again = await get(`${DATA_ORIGIN}/live/event/2027aaa.bin`, {
    "If-None-Match": ok.headers.get("etag"),
  });
  assert.equal(again.status, 304);
  const missing = await get(`${DATA_ORIGIN}/live/event/2027bbb.bin`);
  assert.equal(missing.status, 404);
  assert.equal(missing.headers.get("cache-control"), "max-age=14400");
  assert.equal(missing.headers.get("etag"), null);
  const versioned = await get(`${DATA_ORIGIN}/${S.fx.keyOf("A", "event/2027bbb")}.bin`);
  assert.equal(versioned.headers.get("cache-control"), "public, max-age=31536000, immutable");
  await versioned.arrayBuffer();
});

test("fake site address: rewrites, the html handling, the 404 page and _headers", async () => {
  const headersText = readFileSync(`${OUT_DIR}/_headers`, "utf8");
  const team = await get(`${SITE_ORIGIN}/team/254`);
  assert.equal(team.status, 200);
  assert.equal(await team.text(), readFileSync(`${OUT_DIR}/_shell/team.html`, "utf8"));
  assert.equal(
    team.headers.get("cache-control"),
    headersFor(headersText, "/team/254")["cache-control"]
  );
  assert.equal(team.headers.get("etag"), null);
  const slash = await get(`${SITE_ORIGIN}/teams/`);
  assert.equal(slash.status, 307);
  assert.equal(slash.headers.get("location"), "/teams");
  const html = await get(`${SITE_ORIGIN}/teams.html`);
  assert.equal(html.status, 307);
  const none = await get(`${SITE_ORIGIN}/no-such-page`);
  assert.equal(none.status, 404);
  assert.equal(await none.text(), readFileSync(`${OUT_DIR}/404.html`, "utf8"));
});
