# Backlog

Changes and ideas for the mirror that are recorded but not yet designed or built. Each
item states the outcome wanted and what is still open. An item leaves this file when its
design is written or its change ships.

Recorded Wed 2026-12-16.

## Ready to build

### Fewer record boards

The Records page keeps 14 record boards in two groups: the nine match records and five
team records (Best records, Win rate against expectation, Win streaks, Most matches
played, Most improved teams). This item was marked the more urgent one when recorded.

Five record boards are removed:

| Record board | Reason |
|---|---|
| EPA leaders | It repeats the Teams page for the season, and it opens on auto EPA, which misleads |
| Most unpredictable events | Little value |
| Best team of each region | The Teams page gives this with a region filter |
| Strongest countries | Little value |
| Districts against regionals | Little value |

The last four are the whole group "Event and region records", so the group and its
heading go too. EPA leaders is the only record board with a switch between score parts,
so that switch goes with it.

Each removed record board leaves every place it lives: the backend pipeline, the season
record files, the frontend, the help panels and the tests. No code, data field or
address for a removed record board remains.

The record files are prepared files, so the removal follows the rule "Prepared files
change only by adding" in [CLAUDE.md](../../CLAUDE.md): the pages stop reading the
removed record boards first, and the pipeline stops writing them 7 days after that ship.

Open: what a reader sees at the address of a removed record board (for example
`/records/epa-leaders`), since old links may exist.

### Footer

- The "Sponsored by WCP" link and its logo are removed. WCP no longer sponsors the site.
- The footer says that Popcorn Penguins, Team 6238, maintains the site.

Open: the wording of the maintainer note, whether it links anywhere, and how it credits
the original Statbotics.

### Follow

- The event page has a follow button in its title, as the team page has. Today an event
  can be followed only from the home page's event lists.
- One place lists every followed team and event, with a way to unfollow each and a way
  to clear them all. Today there is no such list and no "clear all".

Open: where that list lives (the home page, its own page, or a menu).

### More rows in long tables

A long table, the Teams page's above all, can be read without paging through it 50 or
100 rows at a time. Today a paged table offers 10, 25, 50 or 100 rows a page; the Teams
page opens at 50.

One of two forms:

- a choice of 250 rows a page, added to the present choices;
- infinite scroll: more rows appear as the reader reaches the end of the table.

The Teams page's default view opens from a file that holds only the season's top 100
teams. Rows past 100 need the season's whole file, so either form reads that file once
the reader goes past row 100.

Open: which form; which tables get it besides the Teams page's; and whether the page
still opens from the top-100 file.

## Needs research first

### Match videos cut from the live stream

Match videos reach the site only when The Blue Alliance lists one, which takes a long
time and is often wrong. The idea is for the mirror to get each match's video from the
event's live stream by its own process.

Research questions, in order:

1. Where The Blue Alliance's match videos come from, and whether The Blue Alliance cuts
   any itself. Its code is open source on GitHub. Believed but not checked: the videos
   are uploaded to YouTube by each event's video volunteers, some with a separate
   uploader tool, and others arrive as user suggestions.
2. Whether the start of a match can be detected reliably from the stream itself. The
   posted match time is not usable for this: events run off schedule.
3. Whether the site links to a moment in the stream's archive or cuts and hosts its own
   clips, and what each needs from Twitch and YouTube.

### Week 1: move the season's score average on a timer

Recorded Thu 2026-12-17, from the replay of 2026-03-07 (the
[server-on-Cloudflare plan](plans/2026-12-17-server-on-cloudflare-plan.md), "Differences
from the approved design", item 12). In week 1 a scored match changes about 20,000 rows
of the row store, nearly all of them only because the season's score average moved, from
which every team's starting rating is made; a match day replayed by the minute is about
550 publishes. The idea: move the average about every 15 minutes, not at every publish.

- **What a client sees**: in week 1, a team that did not just play can lag its exact
  rating by up to 15 minutes; after week 1, every answer is exact as now.
- **To prove first**: that the final values are identical to moving it at every publish
  (the average at the end of each day is the same); how fast the average settles in week
  1, since a threshold on its change may serve as well as a timer.

### Week 1: store ratings relative to the season's average

Recorded Thu 2026-12-17, from the same replay. The row store would hold each team's
rating relative to the season's score average and apply the average when a row is read,
so a scored match changes the rows of that match and its teams, and the one row of the
average, instead of about 20,000 rows.

- **What a client sees**: nothing; answers stay exact and on time.
- **What it costs**: a larger change than the timer above, because the API Worker then
  computes part of an answer instead of serving the row as stored, and the row store's
  schema and the publish step change with it.

## Ideas to revisit

### Multi-event live cast

To be looked at again in February 2027 if there is time. Its practicality is unknown.

One linear stream strung together from the live streams of every event that is running,
like a golf broadcast that moves between players. When a match ends, the live cast picks
the next match to show, favouring close matchups and top teams.

- The choice is not greedy. The live cast may pass over a match that starts in
  10 seconds for a much better one that starts in 2 minutes.
- The live cast may run up to 3 minutes behind live, and no further. It uses that time
  to see what is happening before it chooses.
- Watching the streams shows which match is on the field at each event, and so whether
  the event is running ahead of or behind its schedule.
- This is not strictly a Statbotics feature.

A page showing Twitch's player, or reading anything new from an outside service, needs
the owner to add it to the exceptions of the tenet "pages read only static files" in
[CLAUDE.md](../../CLAUDE.md). The same holds for the match videos above if they bring a
new outside service.

Unknown: whether Twitch and YouTube streams can be switched and delayed inside a page in
any reasonable way. YouTube live streams can usually be rewound; Twitch live streams
generally cannot. Detecting what is on the field from the stream is the same problem as
research question 2 of the match videos.
