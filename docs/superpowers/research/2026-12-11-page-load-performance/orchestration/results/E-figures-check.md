Figures checked about 700 (counted by stated number, ranges counted once), matches about 687, mismatches 10, not traceable 2, arithmetic wrong 1. The counts of figures and matches are approximate; the 13 items below are exact.

A-measurements.md and D-snapshot-of-A-figures.md are identical (`cmp` found no difference). `report.js` was not re-run: the figures were read from the snapshot, `harness/d-*.txt` and `harness/latency/*.txt`, and spot-checked against the file times of `harness/data/` (records 16:19:55 to 17:55:15 UTC = 08:19 to 09:55 PT; run 8 and 9 cold `direct` records 16:30:49 to 16:34:12 UTC = 08:30 to 08:34 PT).

"Report line" is the line in page-load-performance.md.

| # | Report line | Report value | Source value and location | Class |
|---|---|---|---|---|
| 1 | 474-475 and 616 (5.5) | data address connection setup, median 109 ms, cited to "snapshot sections 8 and 9" | snapshot section 8: data address TCP+TLS connect median 120 ms on `direct` (109 ms is the `broadband` row); G-latency.md 1.3: 110 ms (TCP 48 + TLS 61 = 109, pooled); snapshot "What the figures say": "120 ms median to set it up" | mismatch (value against the cited source) |
| 2 | 168-169 (2.2) | script with its compilation is "about three fifths to four fifths" of busy time "on every page and both profiles" | snapshot section 5 trace table, script / main thread busy: cold 0.59 (team-254-2024 `direct`) to 0.83 (teams-2026 `phone`); repeat down to 0.44 (home `direct`, 59 / 135; 0.55 with compile) | mismatch (range) |
| 3 | 271 (2.4.2) | the index is one stage "about 85 ms on an open connection" | the report's own 5.6 says 66 to 68 ms; snapshot section 9 (`manifest.bin` table): 68 / 66 ms `direct`, 63 / 64 ms `broadband`; C-delivery.md section 1: 62 to 68 ms reused. 85 ms is the edge wait of a data fetch (G 1.2: 83 ms), not the index | mismatch |
| 4 | 306 (2.4.4) | Web Analytics beacon "about 10 KB" | no size of the beacon script in A, B, C, D, G or the harness outputs (A lists only the `/cdn-cgi/rum?` request, 0.5 KiB, and the host static.cloudflareinsights.com) | not traceable |
| 5 | 495 (home chain text) | the two home files "took 274 ms on the new connection, against 186 ms for the index" | snapshot section 4, home chain: listing start 400, first byte 674, end 675 (274 / 275 ms); index start 411, first byte 589, end 597 (178 / 186 ms). 274 is first-byte based, 186 is end based; on one basis it is 274 against 178 or 275 against 186 | mismatch (mixed basis) |
| 6 | 601 (5.3) | "the other focus pages 7 to 80 ms" (main-thread time after the last data, `direct` figures) | snapshot section 5: on `direct` the largest of those pages is 70 ms (teams-2027 cold); 80 ms is teams-2027 cold `broadband`. Smallest is 7 ms (team-10500 repeat-expired), which matches | mismatch |
| 7 | 651 (5.12) | header lists "117 KiB" | B-code-paths.md line 569 says "117 KiB"; C-delivery.md section 3 gives 117,465 bytes (= 114.7 KiB); A section 4 wire sizes 93.3 + 22.2 = 115.5 KiB. The unit is KiB in B and bytes in C | mismatch (unit; sources disagree) |
| 8 | 659 (5.12) | beacon in "1,548 of 1,548 page loads" | harness/d-protocols.txt line 67: "runs 1628 runs with beacon 1548" (1,548 of 1,628 records). The 80 other records (in-site moves, compare action) are not stated to be non-page-loads in any source | mismatch (denominator) |
| 9 | 665-666 (Where the measurements disagree) | browser first byte on a new connection "163 to 241 ms" | snapshot section 2 TTFB medians, cold `direct`, focus scenarios: 163 (event-2026new) to 239 (match-2024casj_qm1); `broadband` 186 to 255. No 241 found. The curl side, 143 to 168 ms, matches C section 1 | mismatch |
| 10 | 75-76 (section 1, last paragraph) | in-site design "110 to 250 ms" | the report's own table in 2.2 gives in-site design: about 150, 150, same as semi-warm, 200 to 250, 110 to 160, about 70 (match). Range is 70 to 250 | arithmetic wrong |
| 11 | 588 (5.2) | `api/core/reader.ts:86-97` | B-code-paths.md lines 306 and 588: `reader.ts:87-97` | mismatch (line numbers) |
| 12 | 624 (5.7) | `api/storage.tsx:44-49` | B-code-paths.md lines 214, 583, 664: `storage.tsx:46-49` (line 610: 45-49) | mismatch (line numbers) |
| 13 | 726 (Method) | `curl` "about 850 requests" | C-delivery.md gives 616 timed responses (header) and 634 (section 6), about 300 requests for the Worker invocation count, and no total of 850; harness/delivery row counts (ttfb 448, baseline 120, miss 52, revalidate 48, sizes about 60, trial 14) sum to about 740 | not traceable |

Notes that are not items: the report's 117 KiB agrees with B; the 5.11 wording "Boston and Portland" was not checked against the 86 runs by location (d-edge-location.txt prints only "another location"; A section 8 names BOS, DFW, PDX and SJC for the whole campaign).

## Sections fully checked

- Header paragraph and Terms (dates and times of the measurements)
- 1 Verdict (all figures, including the 126 cold runs, 9 of 14 and 6 of 14, the 9 of 14 range 158 to 247, the 390 to 520 sum, the phone busy range 0.5 to 2.7 s and 4.9 s), except item 10 above
- 2.1 What a page's requests cost to serve (including calibration figures via R-design-decisions-brief.md)
- 2.2 The floors (both tables, every observed figure, the real-latency ranges, the main-thread table and the 255 to 290 ms script range), except items 2 and 3 above
- 2.3 The changes (all figures, including 3,788 files, 6 min 16 s, 104 KB against 430 KB, 68 + 36 ms, 34 to 36 of 46 to 48 ms, 9 + 1 ms, 60 to 270 ms, 360 to 450 ms, 2.2 s of 2.7 s, 0.8 to 1.6 s)
- 2.4.1 to 2.4.5 (all figures), except items 3 and 4 above
- 3 Observed performance: focus table (all 14 rows, all 98 values), other page kinds table, in-site table, spread statements, edge-location ratios (86 of 252, 1.27, 1.13, 0.98, 08:31 to 08:43), slowest-run statement (runs 8 and 9, 08:30 to 08:34), real added round trips table and text
- 4 Where the time goes: the phase table (all 14 rows), the five diagrams' sizes (204, 457, 324, 494, 212 KiB; 624, 11, 399, 20, 4, 104 KiB; 11 icon files 4.3 MB), render and long-task figures, 117 of 126, 160 to 221 ms; except item 5
- 5 Causes 5.1 to 5.12 except items 1, 6, 7, 8, 9, 11, 12 above (5.4 sample from progress.md lines 65 to 69 matches)
- 6 Against the rebuild's decisions (4,133 of 4,152, 69 and 69 ms, 29 requests, 68 ms, 25 pages, 92 to 142 ms, 121 to 394 ms, 30 to 75 s, 22:46)
- 7 Not known (no figures other than 150 ms)
- 8 Method (browser run counts, Chromium 159, record count, dates), except item 13
