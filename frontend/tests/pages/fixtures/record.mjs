// Records the real prepared files the page suite's fixtures are made from, into
// recorded/. Not part of the suite: run by hand, once, when the fixtures need new
// recordings (it reads the live data address with GET only).
//
//   node tests/pages/fixtures/record.mjs
//
// Files kept whole are written as the bytes the data address served. The large lists are
// cut down to what the fixture pages show and written again as zlib JSON; the README says
// how each was cut.
import { mkdirSync, writeFileSync } from "node:fs";
import { deflateSync, inflateSync } from "node:zlib";

const DATA = "https://data-statbotics.popcornpenguins.com";
const OUT = new URL("./recorded/", import.meta.url);
const SEASON_ROWS = 300;
const ICON_TEAMS = [254, 100];

async function getRaw(key) {
  const res = await fetch(`${DATA}/${key}.bin`, { headers: { "User-Agent": "fixture-recorder" } });
  if (!res.ok) throw new Error(`${key}: ${res.status}`);
  return Buffer.from(await res.arrayBuffer());
}

const json = (raw) => JSON.parse(inflateSync(raw).toString("utf8"));
const zip = (obj) => deflateSync(Buffer.from(JSON.stringify(obj)));

function save(name, bytes) {
  writeFileSync(new URL(name, OUT), bytes);
  console.log(`${name}: ${bytes.length} bytes`);
}

// The season list cut to the event's teams and the SEASON_ROWS highest EPAs, in the
// file's own order.
function cutSeason(season, keepTeams) {
  const byEpa = [...season.team_years].sort((a, b) => b.epa.total_points - a.epa.total_points);
  const keep = new Set([...keepTeams, ...byEpa.slice(0, SEASON_ROWS).map((r) => r.team)]);
  return { ...season, team_years: season.team_years.filter((r) => keep.has(r.team)) };
}

async function main() {
  mkdirSync(OUT, { recursive: true });
  const manifest = json(await getRaw("manifest"));
  const histKey = (year, path) =>
    `hist/${Math.max(manifest.hist_epochs?.[String(year)] ?? 0, manifest.hist_epoch)}/${path}`;
  const part0 = json(await getRaw(manifest.team_parts["0"]));

  const event2026 = await getRaw(manifest.blobs["event/2026casnv"]);
  const event2024 = await getRaw(histKey(2024, "event/2024casj"));
  save("event-2026casnv.bin", event2026);
  save("event-2024casj.bin", event2024);
  save("team-254.bin", await getRaw(part0.blobs["team/254"]));
  save("team-254-2024.bin", await getRaw(histKey(2024, "team/254/2024")));
  save("home-listing.bin", await getRaw("home/listing"));
  save("home-live.bin", await getRaw("home/live"));

  const teamsOf = (raw) => json(raw).team_events.map((te) => te.team);
  const season2027 = cutSeason(
    json(await getRaw(manifest.blobs["team_years/2027"])),
    teamsOf(event2026)
  );
  const season2024 = cutSeason(
    json(await getRaw(histKey(2024, "team_years/2024"))),
    teamsOf(event2024)
  );
  save("team-years-2027.bin", zip(season2027));
  save("team-years-2024.bin", zip(season2024));

  const listed = new Set(
    [...season2027.team_years, ...season2024.team_years]
      .map((r) => r.team)
      .concat(teamsOf(event2024))
  );
  const teamsAll = json(await getRaw(manifest.blobs["teams/all"])).filter((t) =>
    listed.has(t.team)
  );
  save("teams-all.bin", zip(teamsAll));
  const eventsAll = json(await getRaw(manifest.blobs["events/all"])).filter((e) =>
    ["2026casnv", "2024casj"].includes(e.key)
  );
  save("events-all.bin", zip(eventsAll));

  const icons = json(await getRaw("icons/2027/0"));
  const teams = {};
  for (const t of ICON_TEAMS) teams[String(t)] = icons.teams[String(t)];
  save("icons-2027-0.bin", zip({ ...icons, teams }));
}

await main();
