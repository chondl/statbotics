# The match-day rehearsal's slice of the 2026 recording

A trimmed copy of the recording of TBA's 2026 season, in the recording's own form
(`manifest.json` and one `{path}.json` per path; see `backend/matchday/recording.py`), read
by the stand-in's tests and the contained rehearsal. The whole recording is in the inputs
bucket (`recordings/2026/`), not in the repository.

## Fetched Mon 2026-12-21 13:52 PT (21:52 UTC)

`python -m matchday.record --season 2026` read all 1,514 paths of the season's cycles from
TBA, long after every event below ended; every answer was a 200. The slice was cut from it
with `python -m matchday.record --trim --events 2026arli,2026txwac,2026txmca`.

## 2026txbel added, fetched Mon 2026-12-21 15:00 PT (23:00 UTC)

A season cycle of 2026 makes its score averages from the season's week 1 matches
(`src/data/avg.py`), so a slice with no week 1 event cannot run the morning's full cycle
(the contained rehearsal's). 2026txbel (TBA week 0, Thu to Sat 2026-03-05 to 03-07, in the
district already sliced) was added: its four event paths and TBA's whole `events/2026` were
fetched with the recorder's fetch (`matchday.record.tba_fetch`), every answer a 200, put
beside the slice's answers, and the slice cut again with `python -m matchday.record --trim
--events 2026arli,2026txbel,2026txmca,2026txwac`. The three earlier events' entries of
`events/2026` came out byte for byte as before, and every 2026txbel team was already on the
team pages (all of them in `district/2026tx/teams`), so only `events/2026`, the manifest and
2026txbel's paths changed. The manifest keeps the recording's fetch time and `answer_ms`.

| Paths | Why |
|---|---|
| `event/2026arli/…` (matches, rankings, alliances, teams/simple) | A regional in play on Sat 2026-03-21 (Wed to Sat, America/Chicago): qualifications from earlier days, the last ones, alliances and the playoffs on the day |
| `event/2026txwac/…` | A district event in play on Sat 2026-03-21 (Thu to Sat, America/Chicago), ending the day with alliances and playoffs |
| `event/2026txmca/…` | A district event that ended on Sat 2026-03-14, before the day |
| `event/2026txbel/…` | A district event of week 1, ended Sat 2026-03-07: the season's score averages |
| `events/2026` | Only those four events' entries |
| `districts/2026`, `district/2026tx/teams` | Only their district, its team list whole |
| `teams/0` to `teams/49` | Every page the pipeline reads, each holding only the teams of the four events and of the district |

`manifest.json` keeps the whole recording's `answer_ms` (TBA's 1,514 answer times, measured
on Mon 2026-12-21), so the slice's waits are drawn from the same times as the season's.
