# Page suite fixtures

The real prepared files the page suite's fixture seasons are made from. They were read
from the data address on Fri 2026-12-11 (Pacific) by [record.mjs](record.mjs), which is
run by hand and is not part of the suite.
[makeFixtures.mjs](../makeFixtures.mjs) turns them into what the fake data address serves.

Each file in `recorded/` is zlib JSON, the encoding of the bucket.

| file                                | prepared file               | kept                                                                        |
| ----------------------------------- | --------------------------- | --------------------------------------------------------------------------- |
| `event-2026casnv.bin`               | `event/2026casnv`           | whole, as served                                                            |
| `event-2024casj.bin`                | `event/2024casj` (hist)     | whole, as served                                                            |
| `team-254.bin`                      | `team/254`                  | whole, as served                                                            |
| `team-254-2024.bin`                 | `team/254/2024` (hist)      | whole, as served                                                            |
| `home-listing.bin`, `home-live.bin` | `home/listing`, `home/live` | whole, as served                                                            |
| `team-years-2027.bin`               | `team_years/2027`           | the rows of the event's teams and the 300 highest EPAs, in the file's order |
| `team-years-2024.bin`               | `team_years/2024` (hist)    | the same cut, with the 2024 event's teams                                   |
| `teams-all.bin`                     | `teams/all`                 | the teams of the two season lists and the 2024 event                        |
| `events-all.bin`                    | `events/all`                | the two recorded events                                                     |
| `icons-2027-0.bin`                  | `icons/2027/0`              | teams 254 and 100                                                           |

## The fixture seasons

- 2027, the current season: events `2027aaa` (unsettled at the test clock `T0`) and
  `2027bbb` (settled), both the recorded 2026casnv under a new key and new dates. Its
  season list carries the season windows; its 11 season parts carry `event_keys`.
- 2026, the trailing season: event `2026ccc` (unsettled at `T0`, before the trailing close
  instant), the same recording again.
- 2024, a past season under `hist/`, with its top-100 file.
- Icon sheets for 2024, 2026 and 2027, part 0: two cells (teams 100 and 254) made with
  `sharp` from the recorded icons, with their sheet indexes; the data-URI icon files are
  served too, as the pipeline still writes them for older builds.

Every file has two versions, A and B, which differ in one marker value: the text
`Marker A` or `Marker B` in a name the page shows, and on the home page the count of
rookie teams. A third state, `closed`, is version A after the trailing close instant, with
2026 a past season.
