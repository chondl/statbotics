// The purge of the fixed addresses (details, "The purge").
//
// After each index write the watcher sends the addresses it changed; the grant purges them
// by URL at the zone. Only the fixed addresses of the starter's own data address may be
// named: the files pages read at an address that does not change, each with an edge copy
// of 60 s, which the design's lateness counts as purged when written:
// - `manifest.bin`, the index (`site_store.INDEX_KEY`);
// - the live copies `live/{path}.bin` (`site_store.LIVE_PREFIX`);
// - the fixed-name files (`backend/src/watcher/files.py`, `is_fixed`): `home/…`,
//   `records/…`, `team_to_events/{year}` and `event_places/{year}`.
// A versioned file (one the index names) is never purged: its address changes with it. A
// list naming any other address is refused whole and nothing is purged. A list is sent in
// requests of at most MOST_URLS addresses, in order.
import type { Settings } from "./settings";

// Cloudflare takes at most 100 addresses in one purge request.
export const MOST_URLS = 100;
export const PURGE_API = "https://api.cloudflare.com/client/v4/zones";

// A logical path's segments: the live copies' names carry `=` (`team_years/2026.part=0`, the
// top-100 file `team_years/2026.limit=100.metric=epa`); without it every purge naming one was
// refused whole, `purge-failed` (seen in the rehearsal Sat 2026-12-26).
const SEGMENTS = "[A-Za-z0-9_\\-.=]+(?:/[A-Za-z0-9_\\-.=]+)*";
const FIXED_PATH = new RegExp(`^/(?:manifest\\.bin|(?:live|home|records)/${SEGMENTS}\\.bin|(?:team_to_events|event_places)/\\d{4}\\.bin)$`);

// Why `url` may not be purged, or null when it may.
export function refusal(url: unknown, dataAddress: string): string | null {
  if (typeof url !== "string") return `not an address: ${JSON.stringify(url)}`;
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return `not an address: ${url}`;
  }
  if (u.protocol !== "https:") return `not https: ${url}`;
  if (u.hostname !== dataAddress || u.port !== "" || u.username !== "" || u.password !== "") {
    return `not at ${dataAddress}: ${url}`;
  }
  if (u.search !== "" || u.hash !== "") return `carries a query or fragment: ${url}`;
  if (u.href !== url) return `not in its plain form: ${url}`;
  if (u.pathname.split("/").includes("..") || !FIXED_PATH.test(u.pathname)) {
    return `not a fixed address (manifest.bin, a live copy or a fixed-name file): ${url}`;
  }
  return null;
}

export type PurgeResult = { status: 200 } | { status: 400 | 403; detail: string } | { status: 502; detail: string };

async function send(files: string[], s: Settings): Promise<string | null> {
  let res: Response;
  try {
    res = await fetch(`${PURGE_API}/${s.zoneId}/purge_cache`, {
      method: "POST",
      headers: { authorization: `Bearer ${s.purgeToken}`, "content-type": "application/json" },
      body: JSON.stringify({ files }),
    });
  } catch (err) {
    return `no answer from Cloudflare: ${String(err)}`;
  }
  const text = await res.text();
  let success = false;
  let errors = "";
  try {
    const parsed = JSON.parse(text) as { success?: unknown; errors?: unknown };
    success = parsed.success === true;
    errors = JSON.stringify(parsed.errors);
  } catch {
    errors = `an answer that is not JSON (${text.length} bytes)`;
  }
  return res.status === 200 && success ? null : `Cloudflare answered ${res.status}: ${errors}`;
}

// The list checked, then its requests. A refusal is 400 (not a non-empty list) or 403 (an
// address outside the fixed addresses); Cloudflare's refusal or no answer is 502 with what
// it said and which request of how many, the later requests not sent. The grant records
// every one of them as `purge-failed`: the list is the watcher's own.
export async function purge(body: unknown, s: Settings): Promise<PurgeResult> {
  const urls = (body as { urls?: unknown } | null)?.urls;
  if (!Array.isArray(urls) || urls.length === 0) return { status: 400, detail: "urls must be a non-empty list" };
  for (const url of urls) {
    const why = refusal(url, s.dataAddress);
    if (why !== null) return { status: 403, detail: why };
  }
  const requests = Math.ceil(urls.length / MOST_URLS);
  for (let i = 0; i < requests; i++) {
    const failed = await send(urls.slice(i * MOST_URLS, (i + 1) * MOST_URLS) as string[], s);
    if (failed !== null) return { status: 502, detail: requests === 1 ? failed : `request ${i + 1} of ${requests}: ${failed}` };
  }
  return { status: 200 };
}
