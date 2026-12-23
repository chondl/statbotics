// The purge of the fixed addresses (details, "The purge").
//
// After each index write the watcher sends the addresses it changed; the grant purges them
// by URL at the zone in one request. Only the fixed addresses of the starter's own data
// address may be named: `https://{DATA_ADDRESS}/manifest.bin` and the live copies
// `https://{DATA_ADDRESS}/live/{path}.bin` (`backend/src/google/site_store.py`, INDEX_KEY and
// LIVE_PREFIX). A list naming any other address is refused whole and nothing is purged.
import type { Settings } from "./settings";

// Cloudflare takes at most 100 addresses in one purge request.
export const MOST_URLS = 100;
export const PURGE_API = "https://api.cloudflare.com/client/v4/zones";

const LIVE_PATH = /^\/live\/[A-Za-z0-9_\-./]+\.bin$/;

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
  if (u.pathname.includes("..") || !(u.pathname === "/manifest.bin" || LIVE_PATH.test(u.pathname))) {
    return `not a fixed address (manifest.bin or a live copy): ${url}`;
  }
  return null;
}

export type PurgeResult = { status: 200 } | { status: 400 | 403; detail: string } | { status: 502; detail: string };

// The list checked, then one purge request. A refusal is 400 (not a list, too many) or 403
// (an address outside the fixed addresses); Cloudflare's refusal or no answer is 502 with
// what it said, which the grant records as `purge-failed`.
export async function purge(body: unknown, s: Settings): Promise<PurgeResult> {
  const urls = (body as { urls?: unknown } | null)?.urls;
  if (!Array.isArray(urls) || urls.length === 0) return { status: 400, detail: "urls must be a non-empty list" };
  if (urls.length > MOST_URLS) return { status: 400, detail: `${urls.length} addresses, more than ${MOST_URLS} in one purge` };
  for (const url of urls) {
    const why = refusal(url, s.dataAddress);
    if (why !== null) return { status: 403, detail: why };
  }
  let res: Response;
  try {
    res = await fetch(`${PURGE_API}/${s.zoneId}/purge_cache`, {
      method: "POST",
      headers: { authorization: `Bearer ${s.purgeToken}`, "content-type": "application/json" },
      body: JSON.stringify({ files: urls }),
    });
  } catch (err) {
    return { status: 502, detail: `no answer from Cloudflare: ${String(err)}` };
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
  if (res.status === 200 && success) return { status: 200 };
  return { status: 502, detail: `Cloudflare answered ${res.status}: ${errors}` };
}
