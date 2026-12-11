// Makes the 2026 top-100 file for variant V3 from the live season file, in the format of
// the current season's top-100 file (backend/src/google/storage.py write_objs: the same
// _read_team_years object over the 100 team-years of highest EPA, sorted by EPA
// descending; zlib-compressed JSON). Checks the shape against the live 2027 top-100 file.
//   node make-top100.js <outFile>
// Reads (GET) the index and two files from the data address.
const fs = require("fs");
const zlib = require("zlib");

const DATA = "https://data-statbotics.popcornpenguins.com";
const get = async (u) => {
  const r = await fetch(u);
  if (!r.ok) throw new Error(u + " " + r.status);
  return Buffer.from(await r.arrayBuffer());
};
const inflate = (b) => JSON.parse(zlib.inflateSync(b).toString("utf8"));

(async () => {
  const out = process.argv[2];
  const manifest = inflate(await get(DATA + "/manifest.bin"));
  const blobs = manifest.blobs || {};
  const k26 = blobs["team_years/2026"];
  const k27 = blobs["team_years/2027.limit=100.metric=epa"];
  if (!k26 || !k27) throw new Error("index lacks team_years/2026 or the 2027 top-100 file: keys " + Object.keys(manifest).join(","));
  const key = (v) => (typeof v === "string" ? v : v.key || v.path || JSON.stringify(v));
  const full = inflate(await get(`${DATA}/${key(k26)}.bin`));
  const top27 = inflate(await get(`${DATA}/${key(k27)}.bin`));
  const total = (ty) => (ty && ty.epa && ty.epa.breakdown ? ty.epa.breakdown.total_points : -Infinity);
  const top = Object.assign({}, full, { team_years: full.team_years.slice().sort((a, b) => total(b) - total(a)).slice(0, 100) });
  const sameTop = JSON.stringify(Object.keys(top).sort()) === JSON.stringify(Object.keys(top27).sort());
  const sameRow = JSON.stringify(Object.keys(top.team_years[0]).sort()) === JSON.stringify(Object.keys(top27.team_years[0]).sort());
  const body = zlib.deflateSync(Buffer.from(JSON.stringify(top), "utf8"), { level: 9 });
  fs.writeFileSync(out, body);
  console.log(`2026 season file ${key(k26)}: ${full.team_years.length} rows`);
  console.log(`2027 top-100 file ${key(k27)}: top-level keys ${Object.keys(top27).join(",")}; ${top27.team_years.length} rows`);
  console.log(`made: ${top.team_years.length} rows, ${body.length} B compressed, ${JSON.stringify(top).length} B JSON; same top-level keys as 2027 top-100: ${sameTop}; same row keys: ${sameRow}`);
  const k1 = Object.keys(top.team_years[0]);
  const k2 = Object.keys(top27.team_years[0]);
  console.log(`row keys only in 2026: ${k1.filter((k) => !k2.includes(k)).join(",") || "none"}; only in 2027: ${k2.filter((k) => !k1.includes(k)).join(",") || "none"}`);
  console.log(`first rows (team, total EPA): ${top.team_years.slice(0, 5).map((t) => t.team + " " + total(t)).join("; ")}`);
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
