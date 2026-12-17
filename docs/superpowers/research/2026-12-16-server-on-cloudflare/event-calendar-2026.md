# The 2026 event calendar

Counted Wed 2026-12-16 from the mirror's own 2026 `events` table (the live Parquet file of that
day); the count of days on which an event is live was added the same evening from the same file.
Part of [the research behind the server-on-Cloudflare design](README.md). The script is
[scripts/calendar.py](scripts/calendar.py).

## Method

- **Match days.** Each event is expanded into one row per day from its `start_date` to its
  `end_date` inclusive, and marked as an offseason event when its `type` is `offseason`. A
  **match day** is a day within the dates of at least one event.
- **Days on which an event is live.** An event is live from 14 h before its start date to
  84 h after its end date, UTC (see [live pages as built](live-pages-as-built.md), section 1).
  At whole-day resolution that window touches the day before the start date and the four
  days after the end date, so each event's dates are widened by one day before and four
  after, and a day counts when at least one event's widened dates include it. This is an
  upper bound: 14 h before a start date reaches the previous day only for part of it.

## Results

| Part of the year | Dates | Events | Match days | Days on which an event is live | Most events on one day | Median events on a match day |
|---|---|---|---|---|---|---|
| Competition season | Tue 03-03 to Sat 05-02 | 212 | 48 | 62 | 38 | 13.5 |
| Offseason events | Fri 05-15 to Sat 12-19 | 129 | 80 | 181 | 16 | 2 |
| Both | | 341 | 128 | 243 | | |
| No event | | 0 | none: 237 days without an event | | | |

48 match days + 80 match days + 237 days without an event = 365 days. Counting each event once
on each of its days gives 692 in the competition season and 241 in the offseason. 2026 had
24,341 matches: 18,164 at competition events and 6,177 at offseason events.
