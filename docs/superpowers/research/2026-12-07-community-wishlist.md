# What the community wants from Statbotics: bugs and small features for the mirror

Written Mon 2026-12-07. This is a list of candidate fixes and small features for the
mirror, drawn from two years of Chief Delphi threads and a look at Match 13.

The owner set the scope: no big changes, a site that is "fundamentally still Statbotics"
and not dramatically more complicated. The document applies that scope test once, by
sorting requests into a table of ones that fit and a table of ones left out. That sorting
is my reading and the owner can move any row. Beyond it the document decides nothing:
rows in each table are in order of the number of people who raised the item, most first,
and which items to build is the owner's call.

After reading this list the owner said that team colors and a rank column are wanted,
and asked six follow-up questions, answered in
[Match 13 ideas, leaderboards, scouting, phones, Blue Alliance data and faster scores](2026-12-07-match13-scouting-phone-scores.md).

Terms used throughout:

- **The mirror** is our fork of Statbotics, served at statbotics.popcornpenguins.com.
- **The original site** is statbotics.io, with its API at api.statbotics.io.
- **The developer** is the original site's author, who posts on Chief Delphi as Strategos.
- **EPA** (Expected Points Added) is Statbotics' rating of a team, in match points.
- **Match 13** is match13.com, a new FRC statistics site launched Wed 2026-09-16.
- **People** in a table is the count of separate Chief Delphi usernames who reported or
  asked for the item in the threads read. It measures who spoke up, not how many are
  affected. "About" marks a count taken from a longer tally than the posts cited in the
  details file. "M13" after a count means some or all of those people were asking it of
  Match 13, not of Statbotics.

The set has two main documents:

| Document | Read after | Explains |
|---|---|---|
| This one | Nothing | The state of the original site, the bug table, the request table, the left-out table |
| [Match 13 ideas, leaderboards, scouting, phones, Blue Alliance data and faster scores](2026-12-07-match13-scouting-phone-scores.md) | This one | Match 13's best ideas, the leaderboard table, what scouting wants, the scouting apps that use Statbotics, phone findings, reasons to visit The Blue Alliance, the options for faster scores |

The evidence behind every row (thread, post number, and what was checked in the mirror)
is in [the details file](2026-12-07-community-wishlist-details.md).

## What was read

Twenty-six Chief Delphi threads, about 11,000 lines of posts, from January 2025 to
Sun 2026-12-06. Eighteen are about Statbotics, chiefly the "Statbotics: 2025 Season" thread
(209 posts) and the "Statbotics: 2026 Season" thread (153 posts). Eight are about Match 13
(295 posts in its launch thread) and six other statistics sites that compete with
Statbotics. Chief Delphi post numbers run past these post counts where posts were deleted. I also browsed Match 13 itself on Mon 2026-12-07, and checked some items
against the mirror's code and live pages.

## The state of the original site

The original site's website is off and its API is still answering. On Mon 2026-12-07,
www.statbotics.io returned the hosting company's "deployment disabled" error,
statbotics.com did not resolve, and api.statbotics.io returned 2026 data.

The developer's last post in the threads is from Sat 2026-06-13. In the week after it,
users report page errors and API errors, and from Thu 2026-07-09 the website "completely
down", with one week in September when it worked. On Sat 2026-11-21 users reported the
website's hosting paused. The developer of Peekorobo, a competing statistics site, wrote on
Sat 2026-08-15 that Statbotics "will not be coming back, at least not under the original
developer". Two posts name the mirror's API as the replacement source for tools built on
the original site's API.

## Bugs users reported

All of these were reported against the original site. The last column says where the
mirror stands, in one of four words: **fixed** (a merged change in the mirror covers it),
**present** (I saw the bug in the mirror on Mon 2026-12-07), **not found** (I looked for
the bug in the mirror and it was not there), **not checked**.

| Bug on the original site | People | In the mirror |
|---|---|---|
| New events, match schedules, championship divisions or alliances do not appear for hours or days | 19 | Not checked. The mirror refreshes hourly and on page reads, a different mechanism from the original site's. Needs a live event to observe |
| API returns errors or is down | About 16 | Not checked beyond the requests made for this document, which all succeeded. The mirror's API is a separate deployment |
| Pages slow, blank, or "team not found" during competition weeks | 13 | Fixed: the mirror serves pages from prepared files. Not yet observed under competition-week load |
| A match result is read before its score detail exists, so the match shows as fouls or zero and EPA and rank are wrong for some minutes | 8 | Fixed: the mirror holds such a result back until the detail arrives. Not yet observed at a live event |
| Search box loses typed text or opens the previous team | 8 | Fixed (merged Mon 2026-12-07) |
| 2015 season shows about 83 teams | 5 | Not found: the mirror's API returns at least 2,000 team records for 2015 |
| Rank simulation ignores ranking-point rule changes made mid-season, and uses regular-season thresholds at district championships | 4 | Not checked |
| An event page shows a different EPA for a team than the team's own page, lasting longer than the few minutes of the score-detail row | 3 | Fixed. The same three people also reported the score-detail row, and the two symptoms may share reports |
| Alliances and playoff tabs stay empty between alliance selection and the first playoff match | 2 | Not checked. Needs a live event |
| "This Week" filter on the events page does nothing | 1 | Not checked. A merged change makes a week given in the page address work, which is a different control |
| A replayed match is not handled | 1 | Not checked |
| Teams page for a past year shows "An error has occurred" | 1 | Not found for 2015, the one year tried |
| Strength of schedule shows "undefined" for a team registered at an event that plays no matches | 1 | Not checked |
| The API documentation page's "try it" control calls the original site | 1 | Fixed: the page loads the mirror's API documentation |

One bug is the mirror's own and nobody on Chief Delphi has reported it. The mirror's page
at `/apikey` says "Use this key to access the Statbotics REST API" and then shows
"Loading..." without end. The page's code is written to ask the original site's API for
the key. I did not trace the request, so why it never finishes is not confirmed. The
mirror's API needs no key, so the page promises something that does not exist.

## Small features and conveniences users asked for

These are the requests that pass the scope test. "Touches" says which part of the mirror
a change would be in, as a guide to its reach, not its effort. The last column uses
**built**, **not built** and **not checked**.

| Request | People | Touches | In the mirror today |
|---|---|---|---|
| Explain what is on the page: the dots beside a prediction (ranking points), yellow figures (projections before a team has played), "unitless" and "normalized" EPA, event rank (by ranking points, not EPA), why EPA can fall after a win | About 20, 8 of them M13, as questions | Website: tooltips and a short glossary | Not built. A blog explains EPA at length, but nothing explains these on the pages where the questions arise |
| API conveniences: all teams' EPA for an event or season in one request, a description of each field, stable field names | About 10, 2 of them M13 | API and its documentation | Not checked which bulk requests exist |
| Go straight to the event being played now, and land on the part of the page that matters | 4 M13 | Website | Not checked |
| Team colors on the bubble charts | 3 | Website | Not built. The developer agreed to this in 2025 |
| A rank number column that follows the current sort and filter | 3, 2 of them M13 | Website | Not checked |
| Click a point on a chart to open that match or year | 3 M13 | Website | Not checked |
| An auto against teleop-plus-endgame view on the bubble chart | 2 | Website | The chart's axes can be chosen from the table's columns. A combined teleop-plus-endgame column is not built |
| Week number shown with a team's next event | 1 | Website | Not checked |
| Alliance number shown on playoff matches | 1 | Website | Not checked |
| Region filters for Northern and Southern California | 1 | Website | Not built |
| Find teams that no longer compete through search | 1 | Website and data | Not checked |
| A calibration page: how often an "80%" prediction came true | 1 | Website and data | Not built |

Three requests are already built in the mirror. Four Match 13 users asked to sort
events by the strength of the teams attending, one writing that they kept reaching for it
"and then remember that it isn't statbotics"; the mirror's events table has sortable
"Max EPA" and "Top 8 EPA" columns. The other two are large in the threads. Nine people asked
for offseason events, which the developer planned to remove; the mirror lists them. Five
asked for an EPA that responds to offseason play, which the developer declined; the mirror
computes a separate EPA within each offseason event, starting from the team's current EPA,
so offseason matches move a rating without changing the season's.

## What Match 13 shows about taste

Match 13 covers the same ground as Statbotics (team ratings, match predictions, event
simulation, an API) with its own rating called xP, plus maps, a district standings page,
team photos and award banners, a daily trivia game and user accounts.

This section is background on what users respond to. It adds no rows to the tables: where
a reaction matches a candidate, the text says so, and I did not check the mirror for the
other praised items.

What people praised, with the number who did:

- **Speed and polish (12).** Pages open at once because the site fetches a page when the
  pointer hovers over its link. One user remarked that Statbotics had set a low bar for
  speed. The mirror's serving of pages from prepared files is aimed at this, and is not
  yet observed under competition-week load.
- **One place for everything (2).** Event pages link to The Blue Alliance, the FIRST
  event page and the YouTube playlist. Team pages show awards and district points beside
  ratings.
- **Rating change after each match (1, warmly).** The match list shows how far a team's
  rating moved in that match.
- **Leaderboards of records (10: 5 for Match 13, 5 for Brennanbibic, another statistics
  site).** Win rate, most wins, largest upsets. Statbotics has a noteworthy-matches page in the same spirit.

What people criticised:

- **Unexplained symbols (8).** "There's a lot of orbs. What do they mean." This is the
  same complaint as the first row of the features table, and the most repeated request
  across both sites.
- **Unexplained method (7).** People asked how xP is computed and were not told.
  Statbotics' published method is an advantage it already has.
- **Colors (3).** Red-green scales are unreadable to color-blind users, and red and blue
  used for anything except the two alliances confuse.
- **Accuracy claims (3).** The claim to beat every other model drew doubt. Match 13's own
  author called EPA "a truly beautiful model and very hard to beat".

## Left out on purpose

These came up and are left out, in my reading, either because they fail the scope test or
for the other reason given in the row. They are listed so that the owner can see the cut
and reverse any row.

| Idea | People | Why it is left out |
|---|---|---|
| API keys and rate limits | 6 | Wanted by tool authors when the original site was failing under load. No such load problem is recorded for the mirror, which has not yet served a competition week |
| Hypothetical events built by the user | 5 | A new product surface. The developer promised it and then dropped it |
| A defense rating | 5 | An analyst in the threads calls the known methods "quite poor" at finding real defenders |
| Counting 2026 endgame fuel outside endgame EPA | 3 | Changes the model's numbers. Users disagreed on whether it is wrong |
| Correcting scoring mistakes made at events | 2 | The developer declined: it means editing match data by hand |
| Accounts, maps, photos, trivia games, phone app, prediction markets | Varies | Match 13's territory. One user's plea about another site: "keep things very minimal" |

## What is not known

- Rows marked "not checked" are of two kinds. Those that say "needs a live event" cannot
  be settled before the 2027 season starts. The rest could be settled now by reading the
  mirror's pages and code, and I did not do it for this document.
- Rows marked "fixed" rest on merged changes, not on watching the mirror through a
  competition week.
- Counts lean toward people who post on Chief Delphi and toward the first week of a launch
  thread. A count of 1 does not mean one person cares.
- Images in the threads were not read, so Match 13's accuracy charts are not assessed.
- The developer has not said the original site is finished. That is the reading of other
  posters and of its hosting status.
