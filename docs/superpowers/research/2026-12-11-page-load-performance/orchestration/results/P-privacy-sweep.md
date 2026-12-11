# P: privacy sweep before publishing

A sweep of the project folder for personal or sensitive details before it goes into a
public repository. Done Fri 12-11, about 16:15 to 16:45 PT.

## What was swept

126 files outside the `data` directories: 29 Markdown (this file not counted), 27 `.js`,
8 `.mjs`, 8 `.sh`, 6 `.py`, 16 `.txt`, 7 `.tsv`, 6 `.json`, 5 `.jsonl`, 5 `.log`,
6 `.html` and 3 `.diff`. No file is over 200 KB. The largest are
[A-measurements.md](A-measurements.md) and
[D-snapshot-of-A-figures.md](D-snapshot-of-A-figures.md) (158 KB each, and byte for byte
the same file), then `harness/latency/proxy-real-100.jsonl` (113 KB) and
`harness/campaign.log` (108 KB). The three `data` directories hold 2,786 files (about
128 MB, 45 MB and 24 MB). They were not swept, because they will not be committed.

Method: pattern searches over every file for the town and provider names, "home",
"wifi" and "wi-fi", "laptop", "mac", the virtual machine's product name, email addresses,
IPv4 and IPv6 addresses, MAC addresses, 32-character hex ids, `ip=` and the other
`/cdn-cgi/trace` keys, `x-forwarded-for`, "token", "secret", "key", "authorization",
"cookie", "account", "zone", "session", user names in paths, scratch-folder paths, model
and tool names, and gendered pronouns. Then a full read of the ledger, every brief,
[H-teams-past-season.md](H-teams-past-season.md) and
[D2-revision-log.md](D2-revision-log.md). The other results and reviews were read by
context searches on the patterns above, plus "owner", "machine", "vantage", "container"
and "browser". Every script, and every text output's head and its pattern hits, were
skimmed.

## Findings and what was done

| file | line | kind | done |
|---|---|---|---|
| [progress.md](../progress.md) | 201-202 | town name and internet provider name (the vantage point) | edited to "a laptop on Wi-Fi to a home cable connection in the San Francisco Bay Area" |
| [progress.md](../progress.md) | 207 | town name ("nearest Cloudflare location to …") | edited to "to the machine" |
| [progress.md](../progress.md) | 211-212 | virtual machine product name, laptop make | edited to "a Linux virtual machine on the laptop above" |
| [progress.md](../progress.md) | 218-219 | laptop make (three times) | edited to "the laptop" and "Chrome running directly on the laptop" |
| [progress.md](../progress.md) | 139 | tool name of other sessions' browsers on the machine | edited to "Two other browsers were open on the machine" |
| [progress.md](../progress.md) | 407 | laptop make ("Chrome on the …") | edited to "desktop Chrome" |
| [briefs/D2-revision.md](../briefs/D2-revision.md) | 29-30 | virtual machine product name, laptop make, town name, provider name | edited to the neutral description |
| [H-teams-past-season.md](H-teams-past-season.md) | 39 | town name and provider name | edited to the neutral description |
| [G-latency.md](G-latency.md) | 355 | other sessions' browsers named by tool and session | edited to "Two other browsers on this machine"; the browser version and start time kept, as a noise source |
| [D2-revision-log.md](D2-revision-log.md) | 163 | laptop make, quoted | edited ("the make became 'the laptop'"). Line 14 already held the neutral wording when it was read: another agent had changed it during the sweep |
| [F-claims-review.md](F-claims-review.md) | 8, 355 | session-specific scratch-folder path (holds a session number) | replaced with `/tmp/scratch` |
| [F-claims-review.md](F-claims-review.md) | 260 | gendered pronoun for the owner | edited to "the owner" |
| `harness/teams-variant/V1.diff`, `V2.diff`, `V3.diff` | the `diff`, `+++` header lines | session-specific scratch-folder path | replaced with `/tmp/scratch` throughout. Only the header paths changed. The hunks are untouched, so the diffs still apply to `frontend/src` |
| `harness/teams-variant/scripts-of-page.txt` | 24, 47, 66, 84 | the same scratch-folder path | replaced with `/tmp/scratch` |
| `harness/delivery/cloudflare-config.json` | 151, 161 | Cloudflare zone id | replaced with "(zone id removed)" |
| `harness/delivery/cloudflare-config.json` | 121, 127, 133 | Worker route ids | replaced with "(route id removed)" |
| `harness/delivery/cloudflare-config.json` | 160, 166 | Worker custom-domain id and certificate id | replaced with "(domain id removed)" and "(certificate id removed)" |

Not found anywhere outside the `data` directories: a person's name, an email address, the
measuring machine's public or private IP address (IPv4 or IPv6), a MAC address, a
hostname, `/cdn-cgi/trace` output (`ip=` and similar lines), `x-forwarded-for`, a token,
an API key, a cookie, an authorization header value, an account id, an R2 access key or a
Google project number.

## Exclusion list

For a `.gitignore` in the project folder:

```
# raw run records, not published
data/
# the delay proxy's per-connection logs: one line for every browser connection,
# including the browser's own background traffic
harness/latency/proxy-*.jsonl
```

`data/` with no leading slash matches every directory named `data` at any depth:
`harness/data/`, `harness/latency/data/` and `harness/teams-variant/data/`. The four
`proxy-*.jsonl` files are `proxy-proxy-0.jsonl`, `proxy-real-50.jsonl`,
`proxy-real-100.jsonl` and `proxy-real-50-first-attempt.jsonl`. They log every
connection made through the proxy: destination host, timings and bytes. They do not log
the machine's address. Besides the site, they record the browser's background
connections to Google sign-in, update and autofill services. They are bulk raw records of
the same kind as `data/`. Excluding them means `harness/latency/proxy-cost.js` cannot be
re-run from the repository. Its output, `proxy-cost.txt`, stays.

## Checked and clean

- **The saved HTML pages** (`harness/delivery/html/*.html`) are the public site's pages.
  The only account-like string in them is the public source-code link to the
  repository's own GitHub page, which stays.
- **`ttfb.tsv`, `ttfb-trial.tsv`, `revalidate.tsv`, `baseline.tsv`, `miss.tsv`,
  `sizes.tsv`** are per-request `curl` timings. Their `ip` column holds Cloudflare's
  server addresses (104.21.15.192 and 172.67.163.203), and the 32-character hex strings
  are the files' public ETags. Bodies were written to `/dev/null`, so the
  `/cdn-cgi/trace` answers were never saved. These files are clean. They are bulk
  per-request records, kept because the delivery result is computed from them. A person
  may still choose to exclude them (see below).
- **`campaign.log`, `teams-variant/campaign.log`, `latency/part3.log`,
  `part3-first-attempt.log`, `direct-now.log`** hold one summary line per run (timings
  and request counts), plus Python asyncio warnings that name only paths under
  `/repos/popcornpenguins/...` and `/usr/lib/python3.12`. They are clean.
- **`b-*.json`, `b-*.jsonl`, `delivery/manifest.json`, `b-manifest.json`,
  `latency/proxy-status.json`, `cloudflare-workers.json`** hold public file sizes,
  headers, ETags, the data index, proxy settings, and Worker script names with
  invocation counts. All of it is clean.
- **Scripts** read the Cloudflare token and account id from the environment by variable
  name only, and never print them. Paths are generic (`process.env.HOME`,
  `/repos/popcornpenguins/...`, `/home/agent/.claude/skills/...` in two briefs). `run.js`
  records only whether a remote address existed (`"yes"`), never the address.
- **Tool and model names in the ledger** (the strand table's model column) and the
  container's CPU and memory limits in the method sections describe the measurement
  setup, not a person. They stay.
- **The ledger's design record**: the owner's decisions, requirements, framing and stated
  assumptions about the site stay. So do the Cloudflare dashboard facts (settings on and
  off, read from screenshots). No other aside about the person, the home or the
  equipment remains after the edits above.

## Scripts that would write identifiers again if re-run

- `harness/delivery/cf_read.py` writes the zone id, Worker route ids, the custom-domain
  id and the certificate id into its output file (they come back in the API's answers).
  If it is re-run, sweep its output again before committing.
- `harness/latency/delayproxy.py --log` writes per-connection logs of the
  `proxy-*.jsonl` kind. They are covered by the exclusion pattern.
- No script writes the measuring machine's own address. The site's home page fetches
  `/cdn-cgi/trace` in the browser, which carries the visitor's address. The harness keeps
  no response bodies outside `data/`. Whether the records under `data/` hold that body was
  not checked, because they are excluded.

## For a person to decide

- **[D-snapshot-of-A-figures.md](D-snapshot-of-A-figures.md)** is the same file as
  [A-measurements.md](A-measurements.md), byte for byte (158 KB). It is clean, and it is
  redundant.
- **Team 6238 as "the owner's team"** (`harness/scenarios.js` line 31,
  [A-measurements.md](A-measurements.md) line 1800, brief A line 60) ties the owner to a
  team. Judged fine, because the repository and the site belong to that team's domain.
- **[R-design-decisions-brief.md](R-design-decisions-brief.md) line 121** says that the R2
  write key reaches every bucket in the account and that replacing it is an open step. It
  quotes the repository's own `DEPLOY.md`, which is already public, so it was left alone.
- **The per-request `.tsv` files under `harness/delivery/`** are clean but bulk. Keep
  them (the delivery result is computed from them) or add them to the exclusion list.
- **The Cloudflare zone id** is shown in the dashboard and is not a secret by Cloudflare's
  own account. It was removed anyway, as the brief asked.

## The two top-level report files, read only

Read at about 16:45 PT, not edited.
[page-load-performance.md](../../page-load-performance.md) and
[page-load-performance-details.md](../../page-load-performance-details.md) hold the
neutral vantage point only: a Docker container inside a Linux virtual machine on a
laptop, on Wi-Fi to a home cable connection in the San Francisco Bay Area. "Wi-Fi",
"laptop" and "Chrome on the laptop" appear, all neutral. Not found in either file: a town
or provider name, the virtual machine's product name, the laptop's make, an email
address, an IP address, a scratch-folder path or a Cloudflare id. The details file
(line 461) says that "two other browsers of other sessions were open on the machine".
That is neutral enough, though "of other sessions" could go.
