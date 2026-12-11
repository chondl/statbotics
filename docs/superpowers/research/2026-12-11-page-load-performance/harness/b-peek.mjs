// Strand B: prints facts the code paths depend on, read from live prepared files (GET only).
// Usage: node b-peek.mjs
import zlib from "node:zlib";

const BUCKET = "https://data-statbotics.popcornpenguins.com";
async function get(key) {
  const res = await fetch(`${BUCKET}/${key}.bin`);
  if (!res.ok) return null;
  return JSON.parse(zlib.inflateSync(Buffer.from(await res.arrayBuffer())).toString("utf8"));
}
const m = await get("manifest");
const part0 = await get(m.team_parts["0"]);
const t254 = await get(part0.blobs["team/254"]);
console.log("team/254 years:", t254.team_years.map((y) => y.year).join(","));
const tte = await get(m.blobs["team_to_events"]);
console.log("team_to_events[254]:", JSON.stringify(tte["254"]));
console.log("team_to_events teams:", Object.keys(tte).length);
const counts = Object.values(tte).map((v) => v.length);
console.log("team_to_events events per team max/mean:", Math.max(...counts), (counts.reduce((a, b) => a + b, 0) / counts.length).toFixed(2));
const sample = Object.keys(m.blobs).filter((k) => k.startsWith("event/2027")).slice(0, 3);
console.log("event/2027 blobs:", Object.keys(m.blobs).filter((k) => k.startsWith("event/2027")).length, sample);
console.log("event/2026 blobs:", Object.keys(m.blobs).filter((k) => k.startsWith("event/2026")).length);
const other = Object.keys(m.blobs).filter((k) => !k.startsWith("event/"));
console.log("non-event blobs:", other.join(" "));
const listing = await get("home/listing");
console.log("home/listing preseason keys:", Object.keys(listing.preseason ?? {}).join(","), "first_start_date", listing.preseason?.first_start_date);
console.log("home/listing top_projected", (listing.preseason?.top_projected ?? []).length, "last_top", (listing.preseason?.last_top ?? []).length);
const ty = await get(m.blobs["team_years/2027"]);
const one = ty.team_years[0];
console.log("team_years/2027 row keys:", Object.keys(one).join(","), "row bytes:", JSON.stringify(one).length);
const competing = ty.team_years.filter((t) => t.competing?.next_event_key).length;
const played = ty.team_years.filter((t) => (t.record?.count ?? 0) > 0).length;
console.log("team_years/2027 rows", ty.team_years.length, "with next_event", competing, "with matches played", played);
const STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000];
const startOf = (n) => STARTS.filter((s) => s <= n % 65536).pop();
const top = await get(m.blobs["team_years/2027.limit=100.metric=epa"]);
const first10 = [...top.team_years]
  .sort((a, b) => b.epa.breakdown.total_points - a.epa.breakdown.total_points)
  .slice(0, 10)
  .map((t) => t.team);
console.log("teams 2027 first page teams:", first10.join(","), "icon parts:", [...new Set(first10.map(startOf))].join(","));
const ty26 = await get(m.blobs["team_years/2026"]);
const first10b = [...ty26.team_years]
  .sort((a, b) => b.epa.breakdown.total_points - a.epa.breakdown.total_points)
  .slice(0, 10)
  .map((t) => t.team);
console.log("teams 2026 first page teams:", first10b.join(","), "icon parts:", [...new Set(first10b.map(startOf))].join(","));
const played26 = ty26.team_years.filter((t) => (t.record?.count ?? 0) > 0).length;
console.log("team_years/2026 rows", ty26.team_years.length, "with matches played", played26, "row bytes", JSON.stringify(ty26.team_years[0]).length);
