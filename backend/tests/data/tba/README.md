# Recorded answers from The Blue Alliance

Answers of TBA's read API v3, stored by path: `event/2026cancmp/alliances.json` is the
body of `GET /api/v3/event/2026cancmp/alliances`. [`tests/fake_tba.py`](../../fake_tba.py)
replays them by path; its docstring lists which of its behaviours were seen and which
are only believed.

## Fetched Thu 2026-12-10 23:46 PT (Fri 2026-12-11 07:46 UTC)

After every event below had ended.

| Path | Why |
|---|---|
| `events/2026`, `events/2027` | Event fields: `timezone`, `playoff_type`, `first_event_code`, `webcasts`, `city` |
| `event/2026cancmp`, `…/matches`, `…/alliances`, `…/rankings` | A finished 8-alliance double elimination with names "Alliance N" |
| `event/2026isios`, `…/alliances`, `…/rankings`, `…/matches/simple` | The FIRST Israel Off Season after the event: its finished alliance list has no `name` and no `backup` |
| `event/{key}/alliances`, `event/{key}/matches/simple` for 2026cmptx, 2026micmp, 2026necmp, 2026orwv, 2022cmptx, 2019casj, 2015casj, 2026cc, 2026nhmm | Every playoff format: division alliances (8, 4 with a fourth robot, 2), the observed 4-alliance routing, round robin, the 2015 average-score playoffs, a best-of-three bracket, offseason double elimination |
| `event/2026txmca/matches/simple` | Placeholder teams 9991 to 9999 in playoff matches |

Fetched Thu 2026-12-10 23:48 PT (Fri 07:48 UTC): `event/2022cmptx`, `event/2019casj`,
`event/2015casj` (event objects; 2019casj has `playoff_type` null), and
`event/2026isios/matches` (full matches with score breakdowns, for item 15's records).

## Recorded during the event: `recordings/2026isios/`

Copied from the spec's evidence folder
(`docs/superpowers/specs/2026-12-07-community-round-1/evidence/tba-2026isios/`), recorded
every five minutes on Tue 2026-12-08; the file name is the UTC time. Times below are
Pacific.

| File | What it shows |
|---|---|
| `alliances-20261208T003558.json` | `null` during qualifications (00:35) |
| `alliances-20261208T011601.json` | The partial list during selection: one captain, picks only (01:16) |
| `alliances-20261208T021105.json` | All eight alliances at once (02:11) |
| `matches-simple-20261208T011101.json` | The 54 qualification matches, the last unscored (01:11) |
| `matches-simple-20261208T021105.json` | The same with the 16-match playoff schedule (02:11) |
| `matches-simple-20261208T031610.json` | The first playoff result (03:16) |
| `rankings-20261208T012324.json` | Rankings, 36 teams (01:23) |

Not recorded here (another unit's): team media and district team lists.
