# Match 13 ideas, leaderboards, scouting, phones, Blue Alliance data and faster scores

Written Mon 2026-12-07. Read after
[the community wishlist](2026-12-07-community-wishlist.md), which this document extends
with six follow-up questions from the owner. Sections 1 to 7 answer them in order;
sections 3 and 4 share the question about scouting. The
evidence (thread and post numbers, pages browsed, code read, commands run) is in
[the details file](2026-12-07-match13-scouting-phone-scores-details.md).

Terms. The mirror, EPA, Match 13 and People are as in the community wishlist; the rest
are new here:

- **The mirror** is our fork of Statbotics, served at statbotics.popcornpenguins.com.
- **EPA** is Statbotics' rating of a team, in match points.
- **Match 13** is match13.com, a statistics site launched in September 2026. Its rating
  is called **xP**.
- **TBA** is The Blue Alliance, the community site that publishes FRC match results and
  from which the mirror takes all its data.
- **The FIRST API** is the official results service run by FIRST, from which TBA takes
  results for official events.
- **OPR** is an older rating that splits each alliance's score among its three teams by
  solving over all of an event's matches. **Component OPR** does the same for one scoring
  category at a time, and TBA shows it on an event's Insights tab.
- **EPA breakdown** is a team's EPA split by scoring category, such as auto, teleop and
  endgame.
- **Replay** is the mirror's recomputation of a whole season's EPA from its matches.
- **People** is a count of separate Chief Delphi usernames in the threads read. "About"
  marks a count taken from a longer tally than the posts cited in the details file.
- **The scope test** is the owner's: no big changes, a site that is "fundamentally still
  Statbotics" and not dramatically more complicated.

Since the community wishlist was written the owner has said two things that this document
takes as given: team colors and a rank column are wanted, and the mirror will replay
EPA continuously during event weekends.

## 1. The best ideas in Match 13

These are the Match 13 features I judge most worth copying, taken from browsing the site
and from its 295-post launch thread. The order is my judgment, most first: I put first the ideas that use data
the mirror already holds and add nothing to learn, whatever the number of people who
praised them. The owner asked for a judgment here; it is not a build order.

| Idea | What Match 13 does | In the mirror today |
|---|---|---|
| Rating change per match | Beside each match in a team's list, how far the rating moved | Not shown. The mirror's API already returns each team's EPA before and after every match, so no new computation is needed |
| Record leaderboards | A page of season records, covered in section 2 | Six score records in the Noteworthy tab of the Matches page |
| Luck table | "Win rate most above expectation" and "most below": teams whose record differs most from what their rating predicts, among the top quarter of teams with 12 or more matches | Not built. Needs only results and predictions the mirror holds |
| Event quick links | Icons on an event page to TBA, the FIRST event page and the YouTube playlist | A TBA icon only |
| One switch for offseason | A site-wide "Offseason" toggle beside the year selector, instead of a filter on each page | Offseason is a week filter on each page |
| Fetch on hover | The site fetches a page when the pointer rests on its link, so the click feels instant | Not checked. The mirror's code has no fetch-ahead of its own, but the framework it is built on can do this by itself. Applies to mouse users only |
| Rank within district | A team page shows rank in the world, country, state and district | World, country and state are shown. District is not |
| Award banners on a team's season | Winner and finalist banners down the side of a team page | Not built. Awards are not in the mirror's data |
| District standings with cutoffs | Each district's points cutoff for its championship and for the world championship | Not built. Needs district points, which the mirror does not hold |

Two things Match 13 does that the threads suggest leaving alone: its symbols (eight people
asked what the dots and orbs mean) and its second pair of ratings, "xP fast" and "xP
slow", which no one in the thread said they used for a decision.

## 2. Record leaderboards in detail

Two sites have leaderboards that people praised. Match 13's are season records, on its
Stats page. Brennanbibic.com, a personal site by the Chief Delphi user BrennanB, has
all-time boards. Ten people asked for or praised leaderboards across Match 13's launch thread and the
Brennanbibic thread.

"Data" says whether the mirror could compute the board from what it holds today (match
results, scores, EPA and predictions) or would need data it does not hold.

| Board | Site | Data |
|---|---|---|
| Highest scores, highest combined scores, highest losing scores | Match 13, and the mirror | Built in the mirror |
| Highest auto, teleop and endgame scores | The mirror; Match 13 has "most endgame points" and "most fuel in a period" | Built in the mirror |
| Biggest upsets: wins by the alliance given the lowest chance | Match 13 | Held. Asked for by 2 people |
| Biggest blowouts, closest playoff finishes | Match 13 | Held |
| Most unpredictable events | Match 13 | Held |
| Best records, with a minimum of 12 matches | Match 13; win rate boards on Brennanbibic | Held. Asked for by 2 people, including an offseason-only version |
| Win rate most above and most below expectation | Match 13 | Held |
| Leaders in auto, teleop, endgame and each bonus ranking point | Match 13 | Held. It is the mirror's Teams table sorted by one column |
| Best team of each region, strongest countries, districts against regionals | Match 13 | Held |
| Win streaks | Brennanbibic | Held |
| Most matches played | Brennanbibic | Held |
| Most blue banners, most awards of any kind | Both | Needs awards from TBA |
| Lifetime district points, rookie classes | Brennanbibic | Needs district points and all-time totals |
| Declines in alliance selection | Brennanbibic. Match 13 shows declines on an event's alliances tab, not as a board | Needs data collected by hand from threads and video |
| Cycle times: which events run matches fastest | Brennanbibic | Needs actual match start times, which TBA publishes. Whether the match time the mirror keeps is the actual one was not checked |

The boards marked "held" could sit in the existing Noteworthy tab without a new page.
The mirror already scopes Noteworthy by year, week and region, which is the "dropdown to
select event type" that one user singled out for praise on Brennanbibic.

## 3. What people want for scouting

Thirty-two threads on scouting were read. The plainest finding is that teams do not want
a statistics site to become a scouting app. A thread asking why there is no universal
scouting app ends with six people saying there never will be one. What teams say they want
is to collect less by hand and to lean on published numbers for the rest.

How teams use Statbotics in scouting today, in their words: "just use statbotics and have
someone watch the matches subjectively"; EPA "is fine at roughly sorting teams at an
event"; EPA "was very helpful when trying to make a picklist having no idea what I was
doing". The same people say where it fails: it cannot tell which robot is best at a role,
it is unreliable for mid-ranked teams, and the finer parts of its EPA breakdown can mislead (one team
showed about a point of scoring at levels it could not reach).

What they ask for, with the number of people, and what a statistics site could do about
each:

| Want | People | What a statistics site can offer |
|---|---|---|
| Check scouts' counts against official scores | About 12 | The official score breakdown for every match of an event in one request or one download. The mirror's API already does this, and no one in the threads knew: all twelve point to TBA |
| A picklist: an ordered list that can be dragged, saved and ticked off during alliance selection | About 8 | Outside the scope test as a tool. Three separate picklist tools already build on Statbotics data, so the mirror's part is to feed them well |
| Work with poor venue internet | About 8 | Pages that a phone keeps after one load. Not built: the mirror has no code for reading a page without a connection, and what a loaded page does when the signal drops was not tested |
| Recent form, the last three to five matches, against the event average | 4 | Derivable from the per-match EPA the mirror holds |
| Know which robot climbed | About 8 name reliability or climbing for a third pick | The official results name the climb level of each robot in each match. The mirror reads only the alliance totals, so a team's official climb rate is available and unused. See below |
| Predicted final rankings before alliance selection | 3 | Built: the event simulation |
| Endgame EPA that counts climbing only. The community wishlist left this out under the name "Counting 2026 endgame fuel outside endgame EPA" | 5, with the 3 counted there | The official per-robot climb data answers the question behind this without changing EPA |
| Component OPR shown beside EPA | 3, all users of picklist tools. Six other people use TBA's component OPR themselves (section 6), so 9 in all | A second rating beside EPA, which the community wishlist does not cover. Listed because the request is specific and repeated |

**Per-robot official data is the one finding that is new.** For 2026, TBA's record of a
match carries, for each of the three robots on an alliance, its tower result in auto and
in the endgame. A 55-post thread titled "Stop scouting data the API provides you" argues
teams should take this from the official record instead of scouting it, and one
contributor, comparing teams' scouting data with the official record, wrote that teams
"fail to count climbs correctly on avg ~20% of the time". A second contributor's week 0
comparison put the climb error at 3.1%, so the size of the problem is disputed. Showing a team's
climb results as counts from the official record, not as an estimate, would give scouts
something no rating can. Two cautions from the same thread: three people
report officials crediting the wrong robot, with no agreed rate, and "tried and failed"
is not recorded.

## 4. Lovat and the other scouting apps

**Lovat** is the scouting system of team 8033. Scouts record a match on a phone in one
app; analysts read averages, notes, match predictions and picklists in a second app.
All teams' reports go into one shared database, and a team chooses whose reports to
count. Its site claims 850 registered teams and 230,000 reports. It is opinionated: no
custom fields, so that data can be pooled.

Lovat takes nothing from Statbotics. In its five threads, 315 posts, the words
Statbotics, EPA and OPR do not appear. Its only outside data is the match schedule, from
TBA and the FIRST API, and that is also its users' largest complaint after upload
failures: seven people could not scout an event because its schedule was missing (week 0
events, offseason events, playoff numbering that differs from TBA's). Its users asked for
a web version and data export; a public interface for other programs to read Lovat data
was asked for and is not offered. So there is nothing to pull from Lovat, and nothing it
has asked a statistics site for.

The apps that do use Statbotics:

| App | What it takes from Statbotics | What its author or users asked of the source |
|---|---|---|
| Viper (team 1073) | EPA for every team at an event, shown on its match schedule, and for predictions before any scouting exists | Added a cache of its own after Statbotics "wasn't getting updated with match schedules this weekend" |
| Scoutradioz (team 102) | EPA breakdown beside scouted data, and a mode with no scouting that shows EPA and OPR only, for teams with "a skeleton crew" | Nothing recorded |
| ObsidianScout (team 5454) | EPA to compare with scouted data | "Due to the unknown future of statbotics.io, that may be changing" |
| Orpheus | EPA, and a check of scouted data against official results | Plans to replace Statbotics with other sites. No reason given |
| Pairwise | EPA breakdown inside its filters of teams by ability | "Trying my best to be polite to the Statbotics servers" |
| FRC Pick List Maker, Quick Pick, AllianceOps | EPA breakdown for a weighted picklist | Component OPR (3 people), a refresh control, fewer requests |
| A public pre-scouting sheet for the world championship (team 1676) | EPA columns for every team in a division | Nothing recorded |

What could be added for these apps. None of it changes the website's existing pages or
the API; all three are things to publish for app authors:

- **A statement that the mirror is staying.** One app author may drop Statbotics because
  its future is unknown, and a second plans to move to other sites.
- **A page for app authors** (this settles part of the community wishlist's "API
  conveniences" row, which said "not checked which bulk requests exist") that shows the one request returning every team at an event
  with its EPA breakdown, and the one request returning every match with its official
  score breakdown. Both exist in the mirror. One picklist author believed each team
  needed its own request and reported loads of "30+ seconds".
- **Permission to cache.** Venue internet is poor, so apps want to fetch once before the
  event. Saying how often the data changes lets them do that safely.

## 5. Statbotics on a phone

I loaded nine pages of the mirror in a desktop browser narrowed to a phone's width of
390 pixels. This is not a test on a real phone: touch behaviour and real loading speed
were not observed. The home, events list, team summary, matches and compare pages fit the
screen. Four pages have problems:

| Page | What happens at phone width |
|---|---|
| Event | Nine tabs sit in one row and three are on screen. Qual Matches, Alliances, Elim Matches, Figures, Simulation and SOS are off the right edge with nothing to show they exist. Whether swiping the row reaches them was not tested |
| Event and Teams tables | The table is about 1,000 pixels wide inside a 358-pixel window. Number and name are not held in place, so scrolling right to reach EPA scrolls the team's name away |
| Team season | Each match table shows the red alliance and cuts off the blue alliance and both scores. The page is 7,600 pixels tall, one long scroll through every event |
| Match | The breakdown table shows the red teams and cuts off the predicted and actual columns and the blue teams |

Three smaller things: the search box is behind a "..." icon in the header; the event
title is cut short with no way to see the rest; and the Teams and Event pages are seven
pixels wider than the screen, so the whole page slides sideways under a finger. On the team season page the
team numbers in the match tables are links less than 28 pixels tall, small for a finger.

What would make it better, all inside the existing pages:

- Let the tab row wrap to a second line or show an edge fade, so that every tab can be
  found.
- Hold the team number and name in place while a table scrolls sideways.
- Give match tables a phone layout: one match per row with both alliances stacked and
  the score beside them, as TBA does.
- Put a "jump to event" list at the top of a team's season page.
- Keep the search box on screen.

The threads say little about Statbotics on phones. In the scouting threads phones are the
main device in the stands, and several people report venues with no signal, so a page
that keeps working after one load matters as much as its layout.

## 6. Why people go to The Blue Alliance

From the threads, people go to TBA for these things, and to Statbotics for ratings,
predictions and simulation. No thread compares the two directly.

| Reason to visit TBA | Evidence | In the mirror today |
|---|---|---|
| Official scores and the full score breakdown | Named by about 12 people as the reference for checking scouts | Built: match pages and the API |
| Match video | Named in 3 threads | Built: a play icon on every match row and a video on the match page |
| Schedule and "when do we play next" | The data every scouting app takes from TBA | Schedules are built. A team's next match at a live event is not called out |
| Component OPR on the event's Insights tab | Named by 6 people for estimating fuel per robot | Not built |
| Which robot climbed | The "Stop scouting" thread, 55 posts | Not built. See section 3 |
| Awards and blue banners | Praised on Match 13; asked for as leaderboards by 2 | Not built |
| District points and standings | One user: "kind of overlooked with TBA and statbotics" | Not built |
| Robot photos | Not in the threads. I include it from knowing TBA | Built: one photo on the team page. The community wishlist's left-out row on photos concerns Match 13's galleries |
| Live webcast | Not in the threads. I include it from knowing TBA | Partly built: the events table has a Video column that links to TBA's live page for the event. Whether the event page itself links to the webcast was not checked |

Four of these could be shown without adding a page or a control. The last two
use data the mirror already reads; the first two each mean reading one more thing from
TBA:

- **Awards** as one line under each event on a team's season page ("Winner, Excellence in
  Engineering"), where the rank and record already are. Needs TBA's awards.
- **Official climb counts** as one line beside the EPA breakdown on a team's event. Needs
  the per-robot fields of section 3.
- **A webcast icon** beside the TBA icon on an event that is being played. The mirror
  already reads each event's webcast address from TBA.
- **Next match** as one line at the top of a team's page while its event is being played:
  the match, the time, and the win probability the mirror already computes.

District points and component OPR each need a new column and a new computation, so they
weigh more against the scope test.

## 7. Getting scores faster

**What the code does today.** The mirror depends wholly on TBA. Every request for events,
teams, matches, rankings and alliances goes to TBA's interface; nothing in the code talks
to the FIRST API. A check for new results runs when someone opens a live event's page, at
most once every 300 seconds, and otherwise once an hour. The check asks TBA whether
anything changed. If so, the mirror replays the whole season's EPA and republishes.

**Where the time goes.** At the 2026 FIRST California Southern State Championship (event key
`2026cascmp`, the event used for every check in this document), TBA had each
match's result a median of 204 seconds after the match started, and 90% within 333
seconds. A match lasts about two and a half minutes, so TBA is typically about a minute
behind the field. The mirror's own wait has three parts: the wait before it looks (up to five
minutes while someone is viewing a live event, up to an hour when no one is), the time to
replay the season, and, when TBA has a score without its detail, a hold until the detail
arrives. I measured neither the replay nor the hold. The first part alone is longer
than TBA's minute, so the delay is mostly the mirror's, not TBA's.

**Could the mirror take scores from the FIRST API instead?** Yes, for official events.
It needs a free account and acceptance of FIRST's terms, which ask for a link back and
obedience to its rate limits. Four costs:

- The FIRST API does not carry offseason events (from my knowledge, not checked against
  the FIRST API). TBA would stay for those, so the mirror
  would have two sources.
- TBA's match records are what the mirror's code understands. FIRST's have different
  names for matches, teams and score fields, so every season's score reader would be
  written twice.
- TBA adds things FIRST does not: match video links, and corrections by its volunteers.
- The most it can save is the minute that TBA is behind the field. A 2017 article by
  TBA's developers says TBA asked the FIRST API for results "every minute or two" during
  events. I found no current figure.

**The options.**

| Option | What changes | What a user sees | Cost and risk |
|---|---|---|---|
| A. Look more often | During event weekends, check TBA every minute whether or not anyone is viewing | Results within about a minute of TBA having them, plus the replay time | More computing during events, which the owner has said is acceptable. TBA asks clients not to poll excessively; the check is a conditional request, one that TBA answers with "nothing changed" and no data when nothing has |
| B. Be told by TBA | TBA offers webhooks: it sends a message to an address the moment a match score is updated. The mirror would start its check on that message | Results as soon as TBA has them, plus the replay time | A new public endpoint to secure. How webhook subscriptions are set per event is not confirmed |
| C. Replay less | Replay only the events that changed, not the whole season | The replay time shrinks | Touches the EPA engine, where a partial and a full run must give the same numbers |
| D. Go to the FIRST API | Read official events from FIRST, offseason events from TBA | At most about a minute sooner than B | The four costs above |

**Recommendation.** A first, since it is a change of schedule and matches the owner's
plan. Then measure the replay time during a live event: if it is more than a minute or
two, C is where the remaining delay is. B is the cleaner form of A once A has shown the
value. D is not worth its cost unless, after A to C, TBA's minute is the largest delay
left.

**Not known.** How long the mirror's replay takes in season; whether the FIRST API
carries any offseason events; TBA's present polling
interval and its webhook delay; the FIRST API's rate limit; whether the 204-second
figure holds at other events.

## What is not known

- Phone findings come from a narrowed desktop browser, not a phone.
- People counts for scouting come from 32 threads, read in two halves by two readers.
  Someone who posted in both halves may be counted twice.
- Match 13 was browsed as a visitor without an account. Features behind sign-in were not
  seen.
- Whether the per-robot climb fields exist for seasons before 2026 was not checked. The
  threads say 2025 had per-robot endgame and auto-leave fields.
