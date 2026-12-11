// Strand B: for event files, how many teams and how many distinct icon parts the event's
// bubble chart asks for (one icons/{year}/{start} file per thousand-team part), with the
// parts' transfer sizes. GET only. Usage: node b-event-icons.mjs <eventKey> [...]
import zlib from "node:zlib";

const BUCKET = "https://data-statbotics.popcornpenguins.com";
const STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000];
async function get(key) {
  const res = await fetch(`${BUCKET}/${key}.bin`);
  if (!res.ok) return null;
  return JSON.parse(zlib.inflateSync(Buffer.from(await res.arrayBuffer())).toString("utf8"));
}
async function size(key) {
  const res = await fetch(`${BUCKET}/${key}.bin`, { method: "HEAD" });
  return Number(res.headers.get("content-length") ?? 0);
}
const startOf = (n) => STARTS.filter((s) => s <= n % 65536).pop();
const m = await get("manifest");
for (const key of process.argv.slice(2)) {
  const year = Number(key.slice(0, 4));
  const live = year === 2027 || year === m.trailing_year;
  const k = live
    ? m.blobs[`event/${key}`]
    : `hist/${Math.max(m.hist_epochs?.[String(year)] ?? 0, m.hist_epoch ?? 1)}/event/${key}`;
  const ev = await get(k);
  if (!ev) {
    console.log(key, "unreadable");
    continue;
  }
  const teams = ev.team_events.map((t) => t.team);
  const starts = [...new Set(teams.map(startOf))].sort((a, b) => a - b);
  let total = 0;
  for (const s of starts) total += await size(`icons/${year}/${s}`);
  console.log(
    `${key}: teams ${teams.length}, matches ${ev.matches.length}, team_matches ${ev.team_matches.length}, icon parts ${starts.length} (${starts.join(",")}), icon bytes ${total}`
  );
}
