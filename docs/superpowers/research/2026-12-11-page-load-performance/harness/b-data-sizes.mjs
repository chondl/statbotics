// Strand B: the prepared files each focus page reads, resolved the way the site's reader
// resolves them (frontend/src/api/core/resolve.ts), with their transfer size, inflated
// size, row counts, and the time to inflate and parse them in Node on this machine.
// GET only, against the data address. Usage:
//   node b-data-sizes.mjs <path> [<path> ...]      logical paths, e.g. team_years/2026
//   node b-data-sizes.mjs --manifest               prints the index's summary
import zlib from "node:zlib";

const BUCKET = "https://data-statbotics.popcornpenguins.com";
const CURR_YEAR = 2027;

function yearFromPath(p) {
  const pats = [
    /^event\/(\d{4})/,
    /^(?:events|team_years|noteworthy_matches)\/(\d{4})(?!\d)/,
    /^team\/[^/]+\/(\d{4})$/,
    /^icons\/(\d{4})\//,
  ];
  for (const re of pats) {
    const m = re.exec(p);
    if (m) return parseInt(m[1], 10);
  }
  return null;
}

async function getBin(url, noCache) {
  const t0 = performance.now();
  const res = await fetch(url, noCache ? { headers: { "cache-control": "no-cache" } } : {});
  const buf = Buffer.from(await res.arrayBuffer());
  const t1 = performance.now();
  return {
    status: res.status,
    bytes: buf.length,
    fetchMs: t1 - t0,
    headers: {
      "content-type": res.headers.get("content-type"),
      "content-encoding": res.headers.get("content-encoding"),
      "cache-control": res.headers.get("cache-control"),
      etag: res.headers.get("etag"),
      "cf-cache-status": res.headers.get("cf-cache-status"),
      age: res.headers.get("age"),
    },
    buf,
  };
}

function decode(buf) {
  const t0 = performance.now();
  const text = zlib.inflateSync(buf).toString("utf8");
  const t1 = performance.now();
  const json = JSON.parse(text);
  const t2 = performance.now();
  return { text, json, inflateMs: t1 - t0, parseMs: t2 - t1 };
}

function shape(json) {
  if (Array.isArray(json)) return { array: json.length };
  const out = {};
  for (const [k, v] of Object.entries(json)) {
    out[k] = Array.isArray(v) ? `array(${v.length})` : typeof v === "object" && v ? `object(${Object.keys(v).length})` : typeof v;
  }
  return out;
}

const m = await getBin(`${BUCKET}/manifest.bin`, true);
const manifest = decode(m.buf).json;

function resolveUrl(path, part) {
  if (path.startsWith("home/") || path.startsWith("icons/")) return { url: `${BUCKET}/${path}.bin` };
  const year = yearFromPath(path);
  const live = year === null || year === CURR_YEAR || (manifest.trailing_year != null && year === manifest.trailing_year);
  if (!live) {
    const epoch = Math.max(manifest.hist_epochs?.[String(year)] ?? 0, manifest.hist_epoch ?? 1);
    return { url: `${BUCKET}/hist/${epoch}/${path}.bin` };
  }
  const v = manifest.blobs?.[path];
  if (v) return { url: `${BUCKET}/${v}.bin` };
  if (path.startsWith("team/")) {
    const n = parseInt(/^team\/(\d+)/.exec(path)[1], 10) % 65536;
    let best = null;
    for (const k of Object.keys(manifest.team_parts ?? {})) {
      const s = parseInt(k, 10);
      if (s <= n && (best === null || s > best)) best = s;
    }
    if (best === null) return { url: null };
    return { needPart: `${BUCKET}/${manifest.team_parts[String(best)]}.bin`, start: best };
  }
  return { url: null };
}

if (process.argv[2] === "--manifest") {
  const blobs = Object.keys(manifest.blobs ?? {});
  console.log(
    JSON.stringify(
      {
        manifest: { bytes: m.bytes, inflated: decode(m.buf).text.length, headers: m.headers },
        schema: manifest.schema,
        cycle: manifest.cycle,
        hist_epoch: manifest.hist_epoch,
        hist_epochs: manifest.hist_epochs,
        trailing_year: manifest.trailing_year,
        blobCount: blobs.length,
        blobSample: blobs.slice(0, 15),
        teamParts: manifest.team_parts,
      },
      null,
      1
    )
  );
  process.exit(0);
}

for (const path of process.argv.slice(2)) {
  let r = resolveUrl(path);
  const steps = [];
  if (r.needPart) {
    const p = await getBin(r.needPart, false);
    const part = decode(p.buf).json;
    steps.push({ part: r.needPart.replace(BUCKET, ""), bytes: p.bytes, headers: p.headers });
    const key = part.blobs?.[path];
    r = { url: key ? `${BUCKET}/${key}.bin` : null };
  }
  if (!r.url) {
    console.log(JSON.stringify({ path, resolved: null, steps }));
    continue;
  }
  const g = await getBin(r.url, path.startsWith("home/"));
  let d = null;
  try {
    d = decode(g.buf);
  } catch (e) {
    console.log(JSON.stringify({ path, url: r.url.replace(BUCKET, ""), status: g.status, error: String(e) }));
    continue;
  }
  console.log(
    JSON.stringify({
      path,
      url: r.url.replace(BUCKET, ""),
      status: g.status,
      bytes: g.bytes,
      inflated: d.text.length,
      inflateMs: +d.inflateMs.toFixed(1),
      parseMs: +d.parseMs.toFixed(1),
      shape: shape(d.json),
      headers: g.headers,
      steps,
    })
  );
}
