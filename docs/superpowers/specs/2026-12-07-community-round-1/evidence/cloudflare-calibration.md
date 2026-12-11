# Cloudflare calibration run for item 16

Run on the mirror's real Cloudflare account (zone popcornpenguins.com) on Thu 2026-12-10,
23:20 to 23:45 PT, with throwaway addresses. Scripts: [calib_r2.py](cloudflare-calibration/calib_r2.py),
[put.py](cloudflare-calibration/put.py), [cors.py](cloudflare-calibration/cors.py),
[wrangler.toml](cloudflare-calibration/wrangler.toml), [_redirects](cloudflare-calibration/_redirects).

## Seen

| Question | Result |
|---|---|
| Can the mirror's present Cloudflare access host the site as static files? | Yes. `wrangler deploy` of an assets-only Worker (no script) with a custom domain succeeded with the existing token. No right to manage Pages is needed |
| Does a request for a hosted file run or bill a Worker? | No. 200 requests to `sitetest-statbotics.popcornpenguins.com` plus six browser page loads: the account's Worker invocation counts listed only `statbotics-proxy` and `statbotics-blob-proxy`; the assets-only Worker never appears |
| Do rewrites serve one file for every address of a kind? | Yes, with status 200 rules using placeholders (`/event/:event_id /_shell/event 200`). A destination whose name contains square brackets (`/event/[event_id]`) answers 307 to its percent-encoded form, so the four shells are copied to bracket-free names under `/_shell/` |
| Do pages work from the hosted files? | Yes: home, Teams 2026, event, team, team season and match pages rendered their data in a browser; no failed request |
| `/apikey` redirect, unknown address | `/apikey` answers 301 to `/docs/api` from `_redirects`; an unknown address answers 404 with the 404 page |
| Can the present access create storage (R2) and a custom domain for it? | Yes: bucket `statbotics-site`, custom domain `r2test-statbotics.popcornpenguins.com` (active after about 4 minutes) |
| Are stored files cached by Cloudflare? | Only by file extension. A file with no extension answers `cf-cache-status: DYNAMIC` every time. A file named `.bin` answers `MISS` then `HIT` |
| Can the present access add a cache rule to cache files without an extension? | No: reading or writing zone rulesets answers 403. So published objects are named `.bin` |
| Is the index's 60-second `Cache-Control` kept? | At Cloudflare's edge yes: a rewritten object was served old for 51 s and new at 62 s. In the response to the browser no: the zone's Browser Cache TTL rewrites `max-age=60` to `max-age=14400` |
| Does a conditional request work? | Yes: `If-None-Match` with the current ETag answers 304; after the rewrite it answers 200. So pages read the index with `fetch(url, { cache: "no-cache" })` |
| Cross-site reads | A bucket CORS policy (any origin, GET and HEAD, ETag exposed) is applied through the API and the response carries `access-control-allow-origin: *` |

## Consequences for the build

- The site is deployed as an assets-only Worker by `wrangler deploy`; `_redirects` and
  `_headers` live in `frontend/public/`, and the export step copies the four shells to
  `/_shell/`.
- Prepared files in R2 are named with `.bin`. The index is read with `cache: "no-cache"`.
- The prepared files get a new address, `data-statbotics.popcornpenguins.com`, because a
  storage custom domain cannot be created on a hostname that already has a DNS record and a
  Worker route. The present address (`blobs-statbotics…`) keeps working unchanged for old
  open tabs and other readers. This differs from the spec's "at the address the prepared
  files have today".
- The site keeps its address. At ship 2 the Worker route on it is removed and the custom
  domain of the assets-only Worker takes its place.

## Not seen

- Whether a cache hit on the storage address is billed as a storage read. Cloudflare's
  pricing page does not say.
- The storage the mirror's files need and the writes a month.
- Whether a response-header rule can hand the visitor's place to the page (item 4): the
  present access cannot manage zone rules at all (403), so "nearest" cannot be set up
  without a change of access.
