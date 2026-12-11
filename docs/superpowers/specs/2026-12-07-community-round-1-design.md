# Community round 1: what users will see

Written Tue 2026-12-08 (Pacific) and revised Thu 12-10 with your feedback on items 1 to 9
and 11 to 15; "Where your review stands" lists what is left. This is a design for you to
approve or redirect, item by item. Nothing in it is built. Each item says what a visitor to the mirror will see, why it
looks that way, what happens at the edges, and its risks. The pictures come from working
HTML mockups of the finished pages, with every item of the round drawn in together.
Pictures made before item 10 was deferred may still show a Records link in the header; it
is not built in this round. The scope test is yours: the site stays "fundamentally still Statbotics", and no item makes it
dramatically more complicated. Items 1 to 15 are your list; item 16 is your rule that pages read only static files, and
item 17 answers your question about how the site came to be slow without anyone knowing. How each item is
built is in the [implementation overview](2026-12-07-community-round-1/implementation-overview.md).

The yellow bands at the top of some pictures are the mockup's own captions, not part of
the page.

## Settled decisions

Team icons in team lists only (item 5); one design per item, with your choices under
"Choices"; the home page shows the current season only, with a preseason state until the
week of its first event (item 4); offseason win-loss records fixed this round (item 15);
the API page at `/docs/api`, because the site's framework reserves `/api`, with `/apikey`
redirecting there and the menu item still "API" (item 2); one label each for "Normalized
EPA", "Playoff Matches" and "Playoffs Only"; the live Webcast link for any event whose dates
include today, of any season (item 9); alliances from the mirror's own data (item 1).

Settled in your review of items 1 to 3 (Thu 12-10):

- **No explanatory sentences on the page.** The original Statbotics screens have none, so
  the round adds none: no lead-in above a table, no caption saying how a number is
  computed, no notice describing what will happen. Explanation lives in the help panels.
  A state that would otherwise be blank keeps one short status line (two lines on item
  1's Alliances tab).
- **The help button is the icon alone**, and the help panel appears and disappears with no
  transition (item 3).
- **US spelling** in everything a visitor reads, and in this document.
- **On a phone the tab row scrolls and shows that it scrolls** (item 3, "The tab row on a
  phone"). A fuller phone design may replace it later.
- **GitHub issues are switched on for the repository and are the preferred way to reach
  the maintainers** (item 2).
- **The API stays as it is.** It answers as the original API does today; the API page
  states plainly what changed in June 2026 (item 2). The page says nothing specific about
  how or how often the mirror fetches data.
- **Item 1 works however alliances arrive**, one pick at a time or all at once. What The
  Blue Alliance does at an official event is recorded at the first events of the 2027
  season (item 1).
- **Pages read only static files that Cloudflare serves** (item 16, Thu 12-10): a core
  tenet of how the mirror is built, for speed and for cost. No page has a fallback to the
  mirror's server. The filtered Noteworthy tab and the filtered Upcoming Matches tab stay
  as they are, as a list of two exceptions that a test keeps from growing. The site and
  the prepared files are hosted by Cloudflare itself, and no Cloudflare Worker runs on a
  request a page makes. The site's server is retired; the mirror's server stays for the
  rebuild and the public API, which stays as it is. The site index is split by how often its parts change.
- **Item 10 (record leaderboards) is deferred** (Thu 12-10). Nothing of it is built in
  this round: no Records page, no Records link in the header or the phone menu, no record
  files, no Records help panels, and the Noteworthy tab stays where it is. Choices 9 and
  10 wait with it. Where another item mentions Records boards, that part waits too.
- **Outside this round:** reworking the refresh to be faster and to
  run continuously on a dedicated server during the season, which you intend to do before
  the 2027 season starts. This round refreshes every five minutes while events are being
  played (choice 5).
- **Outside this round:** moving the repository from chondl/statbotics to the 6238
  organization, and restructuring the branches around a normal main branch. The round
  keeps the repository's address in one place on the site, so the move is a one-line
  change.

## Summary

Approving an item approves the fixes it describes. The operating cost of each item is in
"What this round adds to run".

| # | Item | What the user will see | Section |
|---|---|---|---|
| 1 | Alliances and playoffs before the first playoff match | The Alliances and Playoff Matches tabs appear when qualifications end; the Alliances tab shows whatever alliances The Blue Alliance has posted, whether they arrive one pick at a time or all at once, within about five minutes of the posting, plus the refresh itself; each alliance's chance to win the event appears once all are formed | [1](#1-alliances-and-playoffs-before-the-first-playoff-match) |
| 2 | The API page says no key is required | A plain API page at `/docs/api` saying no key is needed, how to fetch a whole event in two requests, what changed in the API in June 2026, and where to ask questions (GitHub issues). Not at `/api`, which the framework reserves | [2](#2-the-api-page-says-no-key-is-required) |
| 3 | Help on every page | One help button (a question-mark icon) per tab and on the match page opens a short panel that explains what is on the page. On a phone the tab row scrolls and shows that it scrolls | [3](#3-help-on-every-page) |
| 4 | Home page shows what is happening now | One list of every event being played or starting within four days; each row opens into a card with recent matches, upcoming matches and the top 8. Rows for followed teams, followed events and the nearest events start open. Before the season, the season ahead | [4](#4-home-page-shows-what-is-happening-now) |
| 5 | Team icons before team numbers | Every team list shows the team's avatar before its number; sorting never waits for icons | [5](#5-team-icons-before-team-numbers) |
| 6 | Team icons on the bubble chart | Both bubble charts draw teams as their icons, with a Show team icons checkbox under the chart, ticked by default | [6](#6-team-icons-on-the-bubble-chart) |
| 7 | NorCal and SoCal filters | The District filter gains NorCal and SoCal from 2026 on, and California team pages gain a NorCal or SoCal rank card | [7](#7-norcal-and-socal-filters) |
| 8 | EPA Change for each match | Team pages and match pages show how far each match moved each team's EPA | [8](#8-epa-change-for-each-match) |
| 9 | Event quick links | Icon links to The Blue Alliance, FIRST and the webcast beside every event title, and to The Blue Alliance and FIRST beside every team name, with no words beside the icons. No YouTube playlist link: The Blue Alliance publishes none, so there is no source | [9](#9-event-quick-links) |
| 10 | Record leaderboards | **Deferred, not in this round.** The design stays below for a later round | [10](#10-record-leaderboards) |
| 11 | The Events page shows up to 50 events | Each event group shows up to 50 events, Completed newest first, with a jump list and Show all N. Also: Ongoing follows each event's own dates | [11](#11-the-events-page-shows-up-to-50-events) |
| 12 | Playoff matches named and grouped as TBA does | "Playoff Match 4" under round headings with the bracket half, alliance chips, the same name on every page; a phone layout for match tables. The API keeps today's names (choice 13) | [12](#12-playoff-matches-named-and-grouped-as-tba-does) |
| 13 | A rank column that follows the sort and filter | Team tables start with a # column that counts rows in the order shown | [13](#13-a-rank-column-that-follows-the-sort-and-filter) |
| 14 | Team colors on the bubble chart | Dropped: it duplicates team icons. With Show team icons cleared, the charts draw today's light blue dots | [14](#14-team-colors-on-the-bubble-chart) |
| 15 | Win-loss records at offseason events | Offseason event pages show each team's real record, Ranking Score and ranking points instead of zeros | [15](#15-win-loss-records-at-offseason-events) |
| 16 | Pages read only static files | Every page of every season loads from static files that Cloudflare serves, without the 30 to 75 second waits seen today; no page can fall back to the mirror's server | [16](#16-pages-read-only-static-files) |
| 17 | Knowing when the data is wrong | Nothing on the site; you get a failing test before a merge, and an email when the data drifts | [17](#17-knowing-when-the-data-is-wrong) |

## Where your review stands

**Built and live since Fri 2026-12-11 05:30 PT.** What shipped, what was checked, what is
left for you and how to go back are in the
[build report](2026-12-07-community-round-1/build-report.md).

Updated Thu 12-10 22:35 PT. The full record of your feedback, in your words, is in
[the feedback record](2026-12-07-community-round-1/reviews/owner-feedback-pending.md).

| # | Item | Status | Choices still open |
|---|---|---|---|
| 1 | Alliances and playoffs before the first playoff match | Reviewed; your changes applied | None |
| 2 | The API page | Reviewed; your changes applied | None |
| 3 | Help on every page | Reviewed; your changes applied | None |
| 4 | Home page | Redesigned with you and applied; preseason approved | None; six smaller points below |
| 5 | Team icons before team numbers | Approved; icon files as you decided | None |
| 6 | Team icons on the bubble chart | Approved | None |
| 7 | NorCal and SoCal filters | Reviewed; location tables as you decided | None |
| 8 | EPA Change for each match | Approved | None |
| 9 | Event quick links | Reviewed; your changes applied | None |
| 10 | Record leaderboards | **Deferred Thu 12-10; not reviewed** | Choices 9 and 10 wait with it |
| 11 | The Events page shows up to 50 events | Approved | None |
| 12 | Playoff matches named and grouped | Approved | None |
| 13 | A rank column | Approved | None |
| 14 | Team colors on the bubble chart | Dropped | None |
| 15 | Win-loss records at offseason events | Confirmed | None |
| 16 | Pages read only static files | **Rewritten Thu 12-10 to your direction; for you to read** | None |
| 17 | Knowing when the data is wrong | **Rewritten Thu 12-10, much shorter; for you to read** | Choice 17 |

### Still to decide

Each line names a choice and the recommended option, and links to the full subsection.
The list follows the item numbers; it is an index, not a ranking.

- 17. [Email alert (item 17)](#choice-17-email-alert-item-17): add the email alert.

### Smaller points I settled while applying your feedback, for you to confirm or overrule

1. **Home page heading** (item 4): "Events this week (N)".
2. **Home page on a phone** (item 4): four rows start open, as on a computer; the list of
   other events then starts about four screens down.
3. **More than four followed events** (item 4): the first four start open and the rest are
   rows pinned to the top of the list. The mockup does not draw this.
4. **Home page, nothing listed** (item 4): the next-event card of the first design, with a
   Top 8; its picture still shows a Top 5.
5. **The FIRST quick link** (item 9) is the logo's mark without the word "FIRST", which
   would be about 5 pixels tall at this size.
6. and 7. concerned item 10 and wait with it.
8. Replaced by point 14.
9. **Reprocess first, then remove the fallback** (item 16): the round ships twice, and
   every season from 2002 to 2026 is reprocessed between the two ships, so no past season
   shows a page without data. The order is stated once, in
   [item 16](#16-pages-read-only-static-files), "Edge cases".
10. **The event page's signal to the mirror's server is removed** (item 16), because it
    runs the mirror's server and a Worker for each event page opened, and the scheduled
    refresh makes it unnecessary.
11. **The old addresses keep their Workers** (item 16); they carry little traffic.
12. **Item 17 keeps three of its six changes** (the rollover rehearsal, the health checks and
    the email alert). The declared list of files and the check at the end of a ship moved
    to item 16 as guards; the count of fallbacks is dropped with the fallback.
13. **The prepared files get a new address** (item 16), data-statbotics.popcornpenguins.com,
    because Cloudflare's storage cannot take over an address that a Worker already serves.
    The old address keeps working.
14. **Where "nearest" gets the visitor's place** (item 4). Not from a Worker, and the
    mirror's Cloudflare access cannot set a rule for it. Every site Cloudflare serves has
    a built-in address that names the Cloudflare data center serving the visitor (it
    answered "SJC", San Jose, when tried on Thu 12-10). The home page reads that, with no
    permission prompt and no Worker, and places the visitor at that data center's city.
    The place is as coarse as a metropolitan area, and it is wrong for a visitor whom
    Cloudflare happens to serve from a distant data center.
15. **The rebuild's storage key reaches every storage bucket in the account** (item 16)
    until you replace it with one limited to the mirror's bucket.

### Decided

- 1. [Who app authors can contact (item 2)](#choice-1-who-app-authors-can-contact-item-2): GitHub issues, as the preferred contact.
- 2. [How firm the staying statement is (item 2)](#choice-2-how-firm-the-staying-statement-is-item-2): "6238 intends to keep the site and this API running at these addresses in future seasons", with no date.
- 3. [Help button with a word or icon alone (item 3)](#choice-3-help-button-with-a-word-or-icon-alone-item-3): the icon alone.
- 4. [Five confusing things on the site (item 3)](#choice-4-five-confusing-things-on-the-site-item-3): fix the first four on the site; leave the original author's blog post as written and add a box at its top describing what has changed.
- 5. [How often the mirror refreshes while events are being played (item 4)](#choice-5-how-often-the-mirror-refreshes-while-events-are-being-played-item-4): every five minutes.
- 6. [How pages get their team icons (item 5)](#choice-6-how-pages-get-their-team-icons-item-5): one set of icon files per season for every page.
- 7. [NorCal and SoCal before 2026 (item 7)](#choice-7-norcal-and-socal-before-2026-item-7): nothing before 2026, with the one-line explanation (your one exception to the rule against explanatory sentences).
- 8. [The FIRST link at offseason events (item 9)](#choice-8-the-first-link-at-offseason-events-item-9): show it whenever The Blue Alliance has a FIRST code.
- 11. [Phone match row everywhere or on the Playoff Matches tab only (item 12)](#choice-11-phone-match-row-everywhere-or-on-the-playoff-matches-tab-only-item-12): every match table.
- 12. [A mark beside the win prediction color (item 12)](#choice-12-a-mark-beside-the-win-prediction-color-item-12): add the check or cross mark everywhere.
- 13. [Playoff names in the API (item 12)](#choice-13-playoff-names-in-the-api-item-12): the website shows the new names and the API keeps today's values.
- 14. [The event Insights table at 1280 pixels (item 13)](#choice-14-the-event-insights-table-at-1280-pixels-item-13): shorten the RP column headings to match the Teams page.
- 15. [Using FRC Colors data (item 14)](#choice-15-using-frc-colors-data-item-14): no longer needed; item 14 is dropped.
- 16. [Ranks that lag at offseason events (item 15)](#choice-16-ranks-that-lag-at-offseason-events-item-15): include ranks in item 15.

## What this round adds to run

This table is the one place for the round's operating cost. "Live seasons" means the
current season and, until the window close on Mon 2026-12-28 at 00:00, the previous one;
the mirror keeps refreshing both.

| What | How often | If it is skipped, or the outside system disappears |
|---|---|---|
| Past-season reprocess of every season from 2002 to 2026 (items 5, 9, 12, 15, 16) | Once, between the round's two ships (the order is in [item 16](#16-pages-read-only-static-files), "Edge cases"): 25 runs, one season each, each pausing the refresh and the other scheduled work for a length not yet measured, so they are run away from event days. The measured timings are in the [implementation overview's "Rollout"](2026-12-07-community-round-1/implementation-overview.md#rollout) | Past seasons keep today's match names, show no alliance chips or FIRST links, keep 0-0-0 offseason records and placeholder icons, and the fallback cannot be removed (item 16). A run during an event delays that event's results until it ends |
| Reprocess of the current season | Once after the first ship, before the past-season reprocess | New stored fields (time zone, playoff format, FIRST code, webcasts, city) stay empty on events whose data at TBA has not changed since |
| Home page's live file (item 4) | Rewritten at each refresh while events are being played (choice 5); an open home page re-reads it once a minute and downloads it only when it changed | The page keeps its last data, and its Updated line says how old it is |
| Home page's listing file (item 4) | Rewritten when a listed event's team list or details change | New teams or events are missing from the home page until the next rewrite |
| Scheduled refresh while events are being played (choice 5) | Every five minutes (choice 5), in place of today's hourly refresh during those hours | Home page data during an event can be up to an hour old |
| Table of Cloudflare's data centers and their coordinates (item 4) | Made once on the development side and checked into the site; remade when "nearest" is seen to fail for a new data center | A visitor served by a data center missing from the table gets no "nearest"; rows start open for follows only |
| Avatar fetch from TBA and rewrite of the icon files (items 5, 6) | Daily, one request per event of each live season (about 590 a day while two seasons are live), and once a week a full fetch of every event. Only an icon file holding a changed avatar is rewritten (about ten files a season). Runs beside the nightly sweep, outside the refresh, so it never delays results | Icons stay as last built; teams new that day show the placeholder |
| Removing an avatar FIRST has taken down (item 5) | On request | Rerun the avatar fetch (live seasons) or reprocess that season. Otherwise it stays until the next weekly full fetch on current pages, plus the day a browser keeps an icon file, and for ever on that season's pages |
| Location tables (items 4, 7) | Made by a script at season preparation, from FIRST's team and event data, and checked into the code: each California team's and district event's half, and every event's coordinates. 2026 and 2027 are made in this round | The new season has no NorCal or SoCal and no "nearest" events |
| Weekly check of the location tables (items 4, 7) | A scheduled GitHub workflow runs the script once a week and opens a pull request when a table would change (a new team, a new event). Someone merges it and it reaches the site at the next ship. Scheduled workflows must be switched on once for the repository | A team or event added mid-season stays unplaced; item 17's health checks report it |
| California rule check (item 7) | Each season, at season preparation: FIRST's California district details and the two championship rosters | If FIRST moves the line, NorCal and SoCal are silently wrong for the new season |
| Help text review (item 3) | Each season, with season preparation: bonus ranking point names and Breakdown columns | Panels describe last season's game |
| GitHub issues (choice 1, decided) | As they arrive | App authors' questions go unanswered |
| Recording The Blue Alliance through alliance selection (item 1) | Once, at the first official events of the 2027 season: its alliances, matches and rankings answers every five minutes from the last qualification match to the first playoff result | Item 1 rests on one offseason event's behavior; a difference at official events is found by users |
| Health checks (item 17) | Each refresh | Faults in the data are visible only to someone who looks |
| Check at the end of a ship (item 16) | Every ship: one page of each kind opened in a browser, for the live seasons and three past ones | A missing file or a drifted Cloudflare setting is met by a visitor first |
| Cloudflare hosting and storage (item 16) | Every ship uploads the site's files; every refresh writes changed prepared files to Cloudflare's storage | Pages keep the previous ship's site, or the last refresh's data |
| Email alert (choice 17) | At most one email a day | Failed health checks are seen only on request |

## Terms

Names a Statbotics user would not already know. Others are defined where first used.

- **Mirror**: our copy of Statbotics at statbotics.popcornpenguins.com.
- **Mirror's server**: the server at Google that runs the rebuild and answers the public
  API. It stays.
- **Site's server**: the server at Google that sends each page's HTML today. Item 16
  retires it.
- **Refresh**: the mirror's server asks The Blue Alliance (TBA) for changes every five
  minutes while events are being played and once an hour otherwise, on its own schedule;
  no page triggers it. When something changed it recomputes EPA and rewrites its prepared
  files.
- **Rebuild**: all the work in which the mirror's server computes EPA and writes prepared
  files: the refresh and the past-season reprocess.
- **Nightly sweep**: the existing nightly job that rechecks one past season against TBA.
- **Rollover**: the day in October when the site's current season becomes the next year
  (2027 since Thu 2026-11-05).
- **Window close**: the day the previous season stops refreshing, Mon 2026-12-28 for 2026.
- **Prepared file**: a file the mirror writes ahead of time so a page loads without asking
  the mirror's server to compute anything.
- **Site index**: after item 16, the small file every page reads first to find its
  prepared files, without the per-team entries.
- **Static file**: any file Cloudflare serves without the site's server or the mirror's
  server running code: a
  prepared file, a page's HTML, a script. Item 16's rule is that pages read only these.
- **Worker**: a small program Cloudflare runs, and bills, on each request to an address it
  is attached to, whether or not Cloudflare already holds the file asked for.
- **Fallback**: what a page did before this round when its prepared file was missing: it
  asked the mirror's server instead, which is slow whenever that server is busy
  refreshing. Item 16 removes it, except for its two exceptions.
- **Past-season reprocess**: the existing operator command that writes one past season's
  stored data and prepared files again from TBA.
- **Being played**: an event is being played when its dates, in its own time zone, include
  today, in any season.
- **Listed event**: an event of the current season that is being played or starts within
  four days. The home page lists these in season.
- **Listing file** and **live file**: the two prepared files the home page reads; the
  first holds names and details that change rarely, the second the numbers that change at
  each refresh.
- **Help button**: the blue question-mark icon at the right end of a tab's first title
  line; it opens the **help panel** for that tab.
- **Event row**: one listed event's line on the home page; it opens into the **event
  card**, which adds recent matches, upcoming matches and the Top 8.
- **Phone match row**: the phone drawing of one match, two lines tall, red over blue,
  defined in item 12.
- **Win prediction cell**: the colored cell at the right of a match row that names the
  predicted winner and its chance.
- **Alliance chip**: the box before an alliance's teams in a playoff match, "A3" for
  Alliance 3.
- **Division alliance**: at Einstein and at the Michigan, New England, Ontario and Texas
  championship finals, each alliance is a whole division's winning alliance, named after
  the division and with no alliance number.
- **Win Event**: an alliance's predicted chance to win the playoffs.
- **EPA Change**: how far one match moved a team's EPA.
- **Quick links**: the icon links to The Blue Alliance, FIRST and the webcast beside an event's title (TBA
  and FIRST beside a team's name).
- **Team icon**: the team's FIRST avatar for the season, a square before its number.
- **Icon files**: the prepared files that hold a season's team icons, about ten per
  season, split by team number; every page that shows icons reads them.
- **# column**: the first column of team tables, counting 1, 2, 3 in the order shown.
- **Event group**: one of Ongoing, Upcoming and Completed on the Events page.
- **Health check**: a check of the data that runs at every refresh (item 17); a failed
  one is shown on the mirror's server's status page and can send an email.

## 1. Alliances and playoffs before the first playoff match

### What a user sees

Two people reported on Chief Delphi that the Alliances and playoff tabs stay empty
between alliance selection and the first playoff match. Today both tabs appear only once
the mirror holds a playoff match. At the 2026 California Northern State Championship the
last qualification match was scheduled for 11:54 AM on Sun 04-12 and the first playoff
match for 1:35 PM; for most of that gap the alliances existed but the tabs did not.

Under the design the tabs follow the event:

| Moment | Alliances tab | Playoff Matches tab |
|---|---|---|
| Qualification matches still being played | Not shown | Not shown |
| Last qualification match played, no alliance posted yet | Shown, with a status line of two lines | Shown, with "The playoff bracket starts after alliance selection." |
| Some alliances or picks posted, not all | The alliances as far as they are posted, with an empty cell for each pick not yet posted | As above |
| All alliances formed, playoff schedule not posted | The alliances, their EPA after qualifications, and Win Event | Round 1 pairings with predictions; a dash where the start time will go |
| Schedule posted, first match not played | As above | Round 1 matches with their predicted start times |
| During the playoffs | As above; Win Event updated after each match; Record fills in | Played matches with scores; later rounds appear as the bracket fills in |
| After the event | Record for each alliance; Win Event no longer shown | Complete, as in item 12 |
| An event that ended with no playoffs | Not shown | Not shown |

Before any alliance is posted the Alliances tab carries a status line and nothing
else: "**Alliance selection is next.** Qualification matches are over." and, under it,
"The eight alliances appear here a few minutes after The Blue Alliance posts them. Reload
the page to check."

![](2026-12-07-community-round-1/images/matches-before-playoffs-waiting-desktop.png)

*Proposed, desktop: the Alliances tab after the last qualification match, before any
alliance is posted. Not drawn here: the help button.*

**How alliances arrive is seen at one event only, and that event was not an official one.**
At the FIRST Israel Off Season on Tue 12-08, recorded every five minutes, The Blue
Alliance's answer was empty until 01:16, then held one alliance with only its captain for
55 minutes, and at 02:11 held all eight complete alliances together with the full playoff
schedule of 16 unplayed matches. The first playoff result arrived at 03:16. An official
event, run through FIRST's field system, may behave differently: alliances may arrive one
pick at a time. For official events the behavior is believed, not seen.

The design therefore holds under both. The tab shows each alliance as far as it has been
posted, with an empty cell for each pick not yet posted, under the line "Alliance selection
under way". Win Event and the predicted Round 1 wait until every alliance is formed: eight,
or four at a 4-alliance event. If the alliances arrive all at once, the tab goes straight
from the status line to the complete table.

At the Israeli event the complete list and the playoff schedule arrived about an hour
before the first playoff match, and no match result changed in that hour. So whether the
tabs show in that window depends on the mirror reading new alliances and a new schedule
promptly even when no result has changed (see Risks).

The round records The Blue Alliance's alliances, matches and rankings answers through
alliance selection at the first official events of the 2027 season, compares them with the
Israeli recording, and corrects the test stand-in and this item if they differ. The
recordings are in the spec's evidence folder.

Once all are formed the tab is complete. The first column is headed **Alliance**. **Win
Event** comes right after the teams, so a phone shows it without sideways scrolling; at
this event it gave Alliance 1 (254, 1323, 6238) more than 99%, and Alliance 1 won. The EPA
columns show each team's EPA after qualifications, which is what the playoff predictions
use. **Total EPA** is computed as the site does today: the captain, pick 1, and the higher
of pick 2 and pick 3. A backup robot called in is listed as Pick 3. The table has no
lead-in sentence; the tab's help panel explains Win Event, the EPA columns and Total EPA.
The webcast link has a green dot: the event is being played.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-event-alliances-desktop.png) | <img src="2026-12-07-community-round-1/images/final-event-alliances-phone.png" width="300"> |

*Proposed, finished page: the Alliances tab on Sun 04-12 after selection, before Playoff
Match 1.*

At the same moment the Playoff Matches tab lists Round 1, which the bracket fixes by
alliance number (1 plays 8, 4 plays 5, 2 plays 7, 3 plays 6), with predicted scores and win
chances and a dash in the Scores column until the schedule gives a start time.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/matches-before-playoffs-bracket-desktop.png) | <img src="2026-12-07-community-round-1/images/matches-before-playoffs-bracket-phone.png" width="300"> |

*Proposed: the Playoff Matches tab before the schedule. Not drawn here: the help button.
The Round 1 heading ships as "Round 1 · Upper bracket · loser
moves to the lower bracket".*

At events whose alliances are divisions there are no qualification matches and no
alliance selection. The tabs appear when the first division's alliance is known, and the
first column is headed **Division**. While divisions are still finishing, the Alliances tab
is the table of the division alliances known so far, with no message; the bracket and Win
Event appear when all are known.

![](2026-12-07-community-round-1/images/matches-division-waiting-desktop.png)

*Proposed, desktop: Einstein 2026's Alliances tab while three of eight divisions are
known. Not drawn here: the help button, team icons.*

![](2026-12-07-community-round-1/images/matches-division-alliances-desktop.png)

*Proposed, desktop: Einstein's Alliances tab after the event, each division's four teams
and its playoff record. Not drawn here: the help button and team icons.*

**A dash in an EPA column** means the team was not fielded in any match at this event. The
mirror keeps an EPA for a team at an event only if the team played there. An alliance of
four may field a different three in each match, so in some years all four cells fill. At
Einstein 2026 every alliance fielded the same three teams in all its matches (the mirror
holds 24 team records for the 32 alliance members), so each row has one dash: team 3006
for Archimedes, team 1714 for Curie. Nothing on the page explains the dash; the Alliances
tab's help panel does.

### Why this design

- The tabs stay hidden during qualifications so the tab row does not grow with tabs that
  have nothing in them.
- The item puts three status lines on a page and no other prose: the Alliances tab's
  before alliances are posted, "Alliance selection under way" while they arrive, and the
  Playoff Matches tab's before the bracket; without them the tabs would be blank.
- Win Event comes from the same predictions the site makes for every match, played through
  the whole bracket, so it agrees with the match predictions on the same page in every
  season's scoring. It waits for the full list because a bracket of half-formed alliances
  has no meaning.
- Win Event shows ">99%" and "<1%" at the ends because no bracket is a certainty; the win
  prediction cell keeps today's whole percentages, where "100%" means 99.5% or more, as the
  help text says.
- Win Event is shown only while it can change: from the moment all alliances are formed
  until the last final, at events the mirror is still refreshing.

### Edge cases

- **The list is complete** when it holds as many alliances as the event's bracket (eight or
  four) and each has three teams. Whether TBA marks completion itself is not known.
- **TBA cannot be reached**: the page keeps what the mirror last read: the alliances if it
  had them, otherwise the message. Nothing depends on the reader's browser reaching TBA.
- **Formats**: Win Event is shown for the 8-alliance and 4-alliance double-elimination
  brackets and the 2-alliance finals, that is, from 2023 on. Item 12 pictures each.
- **Events from 2002 to 2009**: TBA has no alliances for them, so the Alliances tab is not
  shown; the Playoff Matches tab works from the matches.
- **A team with no EPA yet** (a new second robot at an offseason event): its starting EPA,
  as for every prediction on the site.

### Risks

- The refresh must treat newly posted alliances and a newly posted playoff schedule as
  changes on their own. Today a refresh skips an event whose match results did not change,
  so without this fix nothing changes for users. The browser's own request to TBA goes
  away.
- The observed behavior of TBA during alliance selection comes from one offseason event.
  If official events differ in a way the design does not cover, it is found at the first
  2027 events, by the recording this item adds.
- Depends on item 12 for names, chips and round headings, and fixes two faults: alliance
  numbers are never saved today, and the stored "EPA before playoffs" is one match early
  (5940 at the Northern championship: stored 223.96, true 216.0).
- Past seasons get the corrected Alliances tab after the past-season reprocess.
- Not known: whether TBA marks the list complete, whether it posts picks one at a time at
  official events, and whether it posts division alliances one by one; the design works
  either way.

Mockup: [event-alliances.html](2026-12-07-community-round-1/mockups/final/event-alliances.html).

## 2. The API page says no key is required

### What a user sees

Today `/apikey` says "Use this key to access the Statbotics REST API", promises a limit of
100 requests a minute, and then shows "Loading..." for ever. The mirror's API needs no key
and has no limit. About 10 people asked for API conveniences and six asked about keys and
limits over two years of Chief Delphi threads.

![](2026-12-07-community-round-1/images/small-api-today-desktop.png)

*Today, desktop: the /apikey page.*

The API page lives at `/docs/api`, beside the API reference at `/docs/rest`. `/apikey`
sends the browser there. "API" in the top bar opens it, and the phone menu gains "API"
between Matches and Blog. The page is plain text in the blog's style and answers an app
author's questions in order:

1. Is a key needed? No; the first sentence says so.
2. Where is the API? The base address, in a box that wraps on a phone.
3. How do I get a whole event? Two requests, every team at an event and every match at an
   event, each with a real example from the 2026 Southern California championship and its
   size.
4. How do I behave? Use the event-wide requests, keep a copy of what you fetched (older
   seasons do not change, so fetch them once), accept compressed answers, make large
   downloads one at a time, name your app. The page gives no figure for how or how often
   the mirror fetches or refreshes its data.
5. Will it stay? The page says: "6238 intends to keep the site and this API running at
   these addresses in future seasons." No date (choice 2, decided).
6. How do I move from the original API? Change the address. The mirror answers exactly as
   the original API does today. The original API changed its answers in June 2026, and the
   page says so plainly, because most apps written before then are expected to meet it:
   `epa.total_points` is now a number where it was an object holding `mean` and `sd`, so
   an app reads `total_points` where it read `total_points.mean`; `epa.conf` is gone. A
   two-line before-and-after example shows the fix. Three lines point the Python package
   at the mirror.
7. What changes? A dated list of changes to fields and values, so the promise in choice 2
   is kept. The round's first entries are the API's additions for items 7 and 12, and the
   alliance field that the alliance fix fills in.
8. Questions and problems: GitHub issues, named as the preferred way to reach the
   maintainers, with a link. No other contact is listed.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/small-api-desktop.png) | <img src="2026-12-07-community-round-1/images/small-api-phone.png" width="300"> |

*Proposed: the top of the API page. Not drawn here: the
"What changes" section.*

The June 2026 change is the original author's, made in the original code on Thu
2026-06-11; the same change removed the spread from the rating model, so the mirror no
longer computes `sd` or the confidence range. You decided on Thu 12-10 to leave the API as
it is and be clear about the difference.

GitHub issues were switched on for chondl/statbotics on Thu 12-10. The site holds the repository's
address in one place, so a later move of the repository changes one line.

Every other mention of keys changes too: the API reference's heading text, one line above
the Python package manual, and the blog introduction's "REST" link, which opens the API
page.

### Edge cases

- **On a phone** the requests wrap inside their boxes; longer code examples scroll sideways
  inside their own boxes; the page never scrolls sideways.
- **Outside programs that filter by California half**: the public API accepts NorCal and
  SoCal as district values, as the site does (item 7).

### Risks

- Apps written before June 2026 break on the EPA total until their authors make the
  one-line change. The page cannot prevent that; it can only make the fix easy to find.
- GitHub issues are public and need reading; spam is possible.

Mockup: [api.html](2026-12-07-community-round-1/mockups/small/api.html).

## 3. Help on every page

### What a user sees

The most repeated request in two years of Chief Delphi threads, from about 20 people, is
"explain what is on the page": the dots beside a prediction, the yellow rows, the colors,
"Unitless" against "Normalized" EPA, why Rank on an event page is not the EPA order, why a
team's EPA fell after it won. The help button answers these on the page where they come
up.

Every tab, and the match page, has one help button at the right end of its first title
line: in a table's title bar beside the search, color and download icons; at the end of
the heading on tabs that open with one; at the right edge of the "Summary" line on the
match page; at the end of the first title line on the home page. No column header gets an
icon.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-teams-insights-desktop.png) | <img src="2026-12-07-community-round-1/images/final-teams-insights-phone.png" width="300"> |

*Proposed, finished page: the Teams page, Insights tab, filtered to NorCal and sorted by
Auto EPA. The help button is the last item in the "Team Insights" title bar.*

Six tabs have no title today: both Bubble Chart tabs, a team's season Overview, the
Upcoming tab and both Compare tabs. Each gets a slim **title line** with the tab's name and
the help button.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-title-line-desktop.png) | <img src="2026-12-07-community-round-1/images/final-title-line-phone.png" width="300"> |

*Proposed, finished page: the title line "Overview" added to a team's season Overview tab,
with the help button at its right end.*

The help button is the blue question-mark icon alone, with no word beside it. A screen
reader announces it as "Help", and a computer shows "Help" on hover.

Tapping the help button opens the help panel. The page behind dims but stays in place, so
the reader can close the panel and find the column they just read about. On a computer the
panel sits at the right edge of the window; on a phone it covers the lower part of the
screen and scrolls inside itself. It appears and disappears at once, with no slide or
fade. It closes with its ×, by tapping the dimmed page, or with Escape. Each section is
led by the name of the column, color or control it explains, written as on the page.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/help-panel-match-desktop.png) | <img src="2026-12-07-community-round-1/images/final-teams-insights-help-phone.png" width="300"> |

*Proposed. Left: the match page's help panel on a computer; this picture predates the
finished pages: the match title reads "Qual 25" in today's form. Right: the finished Teams page's help panel on a phone.*

| Page | Tabs with a panel |
|---|---|
| Home page | The page |
| Teams | Insights, Breakdown, Bubble Chart, Figures |
| Events | Summary, Table |
| Event page | Insights, Breakdown, Bubble Chart, Qual Matches, Alliances, Playoff Matches, Figures, Simulation, SOS |
| Team page | Summary (all years), a season's Overview, a season's Figures |
| Match page | The whole page |
| Matches | Upcoming and Noteworthy |
| Compare | This Year, All Time |

The text of the 23 panels for today's pages is written and checked against the site's
code and live data; approving this item approves that text, in
[help-content.md](2026-12-07-community-round-1/notes/help-content.md). No help text exists
yet for the home page. It is written to the same
standard during the build and comes to you for approval before item 3 ships. Because the
pages carry no explanatory sentences, that text must also take in what the first drafts of
the pages said in prose: how the preseason
projection is made, what EPA Change is and that playoff matches count one third, and that
an offseason event has its own EPA.

A sample of the voice: the match page's panel, which clears up the most common confusion,
EPA falling after a win.

> **Match**
>
> What Statbotics predicted for this match, and what happened.
>
> **Summary** shows the predicted score, the favorite's chance of winning and the final
> score. A predicted score is three EPAs added up, plus an allowance for penalty points
> (about 4% in 2026). The chance comes from the gap between predicted scores: in 2026 a
> 30-point gap meant about 61%, a 100-point gap about 81%. 100% means 99.5% or more, not a
> certainty.
>
> **Match Breakdown.** Each team column is that team's EPA going into the match (for a
> match not yet played, its EPA today). Predicted adds up the three teams; Actual is the
> official score. Fouls is penalty points awarded to the alliance. RP1, RP2 and RP3 are
> the season's bonus ranking points (Energized RP, Supercharged RP, Traversal RP). In
> those rows Predicted is the chance of earning it and Actual is 1 if the alliance did.
>
> **Colors.** Team cells use the key below the table. Predicted and Actual use three
> times those cutoffs, the level of three such teams together.
>
> **Why EPA can fall after a win.** EPA follows points, not wins. In Qual 25 at the 2026
> California Northern State Championship, red (6962, 254, 1678) won 617 to 294 but fell
> far short of its predicted 835, so each red team's EPA dropped 14.2. Blue lost but
> scored about 100 more than its three EPAs, so each blue team's rose 6.7. *How EPA works*
>
> New to EPA? *Read the short introduction*

#### The tab row on a phone

Today every tab is a fixed 128 pixels wide, in one row that scrolls sideways with its
scrollbar hidden. A 390-pixel phone shows three tabs and gives no sign that more exist; an
event page has up to nine.

On a phone the row stays a row and shows that it scrolls. Each tab is as wide as its
words, so four or five fit. Where tabs are cut off, the row fades out at that edge. The
selected tab scrolls into view when the page opens. A computer keeps today's row. This
applies to every page with tabs.

| Row at its start | Row scrolled to a later tab |
|---|---|
| <img src="2026-12-07-community-round-1/images/final-tab-row-phone.png" width="300"> | <img src="2026-12-07-community-round-1/images/final-tab-row-scrolled-phone.png" width="300"> |

*Proposed, phone: the event page's tab row.*

You chose this on Thu 12-10 over a drop-down list of tabs and over a hamburger menu, which
already means site navigation in the top bar. A fuller phone design may replace it later.

### Why this design

- One button per tab, never on column headers: a reader learns one place to look, and a
  table with 15 columns does not grow 15 icons.
- The icon alone: a circled question mark is a well-known sign for help and needs no word
  (choice 3, decided).
- The help panels carry all of the round's explanation, so the pages themselves gain no
  explanatory sentences.
- A panel, not a new page: the reader keeps their place in the table.
- Each panel reads in about a minute on a phone; depth is one link away in the blog, and
  each link lands on the exact paragraph.
- Six explanations recur (what EPA is, the colors, the RP columns, negative numbers, how
  to read a match row, offseason events); each is written once and appears word for word.

### Edge cases

- **Old seasons**: sections about Auto, Teleop, Endgame and bonus ranking points are left
  out before 2016; bonus ranking point names are filled in per season; a past season's
  panel explains Normalized EPA, the current season's Unitless EPA.
- **Before Week 1**: the Teams panel adds that points are on a stand-in scale (every team
  gets the same placeholder values before its game exists) and only the order of teams
  means anything.
- **A tab with nothing in it yet** keeps its help button; its panel says what will appear.
- **No signal in the stands**: panels open once the page has loaded.
- **Five confusing things on the site**: four are fixed on the site and the blog post gains
  a box describing what changed (choice 4, decided).

### Risks

- The text describes how the site computes things; if a computation changes, its panel
  must change with it.
- Not known: whether drag-to-zoom on the bubble chart works under a finger, which the
  Bubble Chart panels describe.

Mockup: [teams-insights.html](2026-12-07-community-round-1/mockups/final/teams-insights.html).

## 4. Home page shows what is happening now

### What a user sees

Today the home page is a picture, the line "Modernizing FRC Data Analytics", one sentence
about EPA and two buttons. A student in the stands has to go to Events, pick the year and
find the event. Four people asked Match 13, a newer statistics site, for a way to go
straight to the event being played now.

![](2026-12-07-community-round-1/images/home-today-desktop.png)

*Today, desktop: the home page.*

The proposed page follows the current season (2027 now). Every state keeps a short intro
band with the site's existing sentence about EPA, word for word as today, and the Explore
Teams and Read Blog buttons; the picture goes.
Under it a heading says what the page shows, and on the right the Updated line. The page
reads new data every minute while open, without reloading or losing the reader's place.

**The Updated line.** The line shows one of three states, worked out from two stamps the
live file carries (the last change and the last check), with no call to the mirror's
server:

- Green, "Updated 11:31 PM, 2 min ago": the page's data changed recently.
- Amber, "Checked 2 min ago. No new results for 47 min.": shown when no result has arrived
  for 20 minutes although a match was due. The mirror checked and TBA had nothing new: a
  field delay, or TBA has not posted.
- Amber, "Not checked since 10:12 PM. Results may be behind.": shown when no check has
  succeeded for 15 minutes. TBA could not be reached, or the mirror's refresh is stuck.

**Preseason**, from the rollover until the Sunday before the week of the season's first
event (for 2027, until Sun 2027-02-21). The first block shows the season's shape: four
figures, a calendar by week (the range of start dates of that week's events, a bar for
their number, their types and places; each line opens the Events page for that week), an
"At a glance" block with events by type, teams by country and the Championship, and the
first five events. The second block shows the top 10 teams by projected EPA, as Normalized
EPA, each with its first event; and last season's champions and top 5. No sentence
explains the projection on the page; the home page's help panel does. You approved this
state on Thu 12-10.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-home-preseason-desktop.png) | <img src="2026-12-07-community-round-1/images/final-home-preseason-phone.png" width="300"> |

*Proposed, finished page: the preseason state with the mirror's real 2027 data on
Tue 12-08. The phone picture shows the first two screens.*

**In season: one list of events.** The page lists every **listed event**: each event of
the current season that is being played or starts within four days. Midweek, when only an
overseas event is being played, the list already holds the coming weekend's events. The
heading is "Events this week (44)", with the number of listed events.

Each listed event is an **event row** that opens into an **event card**. Tapping the row
opens or closes it; a chevron at its left end shows which.

- **The event row** shows the event's name and place, a Webcast link when the event has
  one (with a green dot while it is being played), its stage with a thin bar that fills as
  qualification matches are played ("Quals 51 of 54", "Alliance selection", "Playoffs"),
  the latest result, what is next ("Quals 52 at 10:33 AM", "Break, Quals 14 at 11:01 AM",
  "Playoffs about 10:51 AM"), and a Follow button. The event's name is the link to its
  page.
- **The latest result** is one line: the match name, the winning alliance's three team
  numbers on that alliance's color, the score with the winner's first and in bold
  ("**208**–122"), and a check or cross for the site's prediction. The losing alliance's
  teams are in the card.
- **The event card** adds three parts under the row, side by side on a computer and stacked
  on a phone: Recent matches (the last three with a result), Upcoming matches (the next
  three, with TBA's estimated start, which moves later when the event runs late), and the
  **Top 8 by rank**, one line per team: rank, icon, number, name, record and EPA. The rank
  is the event's official qualification ranking. The card has no foot line.
- **An event that has not started** shows its start day ("Starts Wed") in place of its
  stage. Its card shows the Top 8 by EPA of its registered teams and "Schedule not posted
  yet", or its first matches once the schedule is posted.

There is no "Show more" button and there are no filters: a week has at most about 50
events, and the list is built to be scanned by eye.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/home-collapsible-desktop.png) | <img src="2026-12-07-community-round-1/images/home-collapsible-phone.png" width="300"> |

*Proposed, working mockup, rebuilt from real 2026 data as on Sat 03-21 at 10:30 AM PT: 38
events being played and 6 starting within four days. The reader is near San Jose and
follows team 6238 and the PNW District SunDome Event. Four rows start open: SunDome
(followed), then the three nearest. The phone picture shows the first two screens. Not
drawn: alliance chips on playoff rows.*

![](2026-12-07-community-round-1/images/home-collapsible-all-closed-desktop.png)

*Proposed, desktop: the same page with every row closed, the whole week on one screen and
a half.*

**Which rows start open.** Up to four, chosen in this order:

1. Listed events that a followed team is registered at.
2. Followed events.
3. The listed events nearest the reader, until four are open.

Events being played come before events not yet started within each step. If the reader
follows more than four events, the first four start open and the rest are rows pinned to
the top of the list. Under those, every other listed event follows in alphabetical order.

**Follow.** A reader follows an event with the Follow button on its row, and a team with
the same button on the team's page or by typing its number in the "Team #" box at the
right end of the list's top line. Followed teams show beside the box as small chips with
an × to remove them. A reader can follow several teams. Follows are kept in the reader's
browser only; there are no accounts and nothing is sent to the mirror. In a card, a
followed team's line in the Top 8 is marked; a followed team outside the top 8 gets its
own line under the table with its rank. Following a team changes which rows start open at
the next visit, so rows do not move while the reader is looking at them.

**Remembered.** The page remembers, in the browser, which rows the reader opened and
closed. Coming back to the page, or returning from an event page, shows the same rows
open. A reader's own opening or closing of a row overrides the starting rule for that
event.

<img src="2026-12-07-community-round-1/images/home-collapsible-toggled-phone.png" width="300">

*Proposed, phone: the reader has closed the SunDome card; the three nearest stay open.*

**Nearest, without asking for location.** The page never asks the browser for the
reader's location. Cloudflare serves the site from the data center nearest each visitor,
and every site it serves has a built-in address that names that data center. The page
reads it, with no code running on the mirror's server and no Worker, and takes the data
center's city as the reader's place. The page uses it in the browser only, to
sort events by distance; it is not stored or sent anywhere. Each event's coordinates come
from a table checked into the code, made by a script at season preparation and kept
current by a weekly check (item 7 describes both). The script takes the coordinates from
the data behind FIRST's event search, which has them for every official regional and
district event (197 of the mirror's 2026 events, none without coordinates). FIRST does
not list offseason events (125 in 2026); the script places those by the city TBA gives,
and a division of a championship takes its championship's place. TBA itself publishes no
coordinates for events. City precision is enough, since the reader's place is no finer.
This rests on a belief not yet checked: which Cloudflare feature delivers the
visitor's place to the page on the mirror's plan. If none does, step 3 is dropped and a
reader who follows nothing sees every row closed, in alphabetical order.

**Nothing listed**, in season (no event being played or starting within four days): an
event card for the next event to start shows its name, place, dates, week and district,
"Starts in 6 days", the Top 8 by EPA of its registered teams, "At a glance" (teams;
strength, its place among the season's events by Top 8 EPA, the EPA of each event's
8th-best team; events that week; whether the schedule is posted) and the next five events.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-home-none-desktop.png) | <img src="2026-12-07-community-round-1/images/final-home-none-phone.png" width="300"> |

*Proposed, finished page: nothing listed, as on Mon 2027-02-22. The picture shows a Top 5;
it ships as a Top 8. "124th of the 190 events with teams listed": 2027 has 224 events in
the mirror, of which 34 have no teams yet and cannot be placed.*

**How the page gets its data.** The home page reads two prepared files and never calls the
mirror's server. Both are served by Cloudflare like the site's other prepared files.

| File | Holds | Changes | Size for the 44 events pictured |
|---|---|---|---|
| **Listing file** | Each listed event's name, place, dates, type, coordinates and webcast, and its registered teams with their names | Rarely: when a team list or an event detail changes | 48 KB; 19 KB compressed |
| **Live file** | Each listed event's stage, three recent and three upcoming matches and its ranking, by team number, with scores, predictions, records and EPA; no names. Also the two stamps of the Updated line | At each refresh during events | 22 KB; 8.4 to 8.7 KB compressed as measured, about 9 to 11 KB with the fields the measurement left out |

The page re-reads both files once a minute while open, with a conditional request: a file
that has not changed downloads nothing. The rule behind the split, which the round's other
new files follow too: small data that changes often is kept apart from large data that
changes rarely. On the busiest Saturday of 2026 the live file's contents differed from the
minute before in 566 of 720 minutes, so how much a page left open downloads depends on how
often the mirror refreshes (choice 5): about 0.1 MB an hour at a refresh every five
minutes. Because every listed event's card is already in the live file, any row opens at
once.

### Why this design

- One list with rows that open replaces separate layouts for a quiet week and a busy
  week: the page is the same shape every day of the season.
- A week has at most about 50 events (44 listed on the Saturday pictured) and a reader
  cares about two to four. Follow, followed teams
  and nearness pick those without accounts and without asking for location.
- The Top 8 is by rank because rank decides alliance selection, and eight is the number
  of alliance captains at most events; EPA beside it shows which leaders are strong and
  which had a weak schedule.
- The row shows only the winning alliance, so the latest result fits on one line at every
  width; the card has the rest.
- The event card is too narrow for the full match table, so its matches use the phone
  match row at every width.
- The Updated line tells a delayed field apart from a mirror that cannot check.
- The page costs the mirror's server nothing however many people leave it open.

### Edge cases

- **Schedule not posted**: stage "Not started"; "No matches yet"; "Schedule not posted
  yet"; the table is the Top 8 by EPA.
- **Alliance selection**: stage "Alliance selection"; next reads "Playoffs about 12:30
  PM"; the Top 8 keeps the final qualification ranking. In the playoffs it is titled Top 8
  after quals.
- **After the final**: stage "Finished"; Upcoming matches becomes the winning alliance; the
  event leaves the list when its last day ends in its own time zone.
- **Overnight**: next gives the day, "Break until Tue 8:00 AM".
- **A match played but not yet scored**: "Quals 41, result not in yet" stays among Recent
  matches until three later matches have results, then drops out.
- **After the season's last event**: "No more 2027 events are scheduled." with a link to
  the season.
- **Long names**: event names end in "…" on a closed row and wrap on an open one; team
  names in a Top 8 end in "…".
- **Offseason events of the current season** are listed like any other, with their real
  records (item 15). Events of an earlier year never appear, even while being played after
  the rollover; their pages still work from Events and search.
- **A canceled event** that keeps its dates shows as Not started and leaves with its
  dates; a followed event that no longer exists drops out.
- **A followed team at no listed event** opens nothing; its chip stays beside the box.
- **An event the coordinates table does not have** (added since the last weekly check):
  it is left out of the nearest step and stays in the alphabetical list.
- **A reader on a phone network** may be placed hundreds of miles off; Follow overrides
  nearness.
- **The browser cannot store choices** (storage blocked, a private window, or Safari after
  a week away from the site): Follow and open rows work for the visit and may be forgotten.
- **Times** appear in the reader's own clock, in the 12-hour form the site uses.

### Risks

- How fresh the page is depends only on how often the mirror refreshes on its own
  (choice 5); no reader's page can hurry it.
- The page decides which events are listed from their dates and time zones, so it never
  shows a finished event as being played, even when no refresh has run overnight.
- Nearness rests on Cloudflare's built-in address naming the data center that serves the
  visitor (seen on Thu 12-10). The place is a metropolitan area at best, and wrong when
  Cloudflare serves a visitor from a distant data center; when the page cannot read it,
  the starting rule uses follows only.
- Event coordinates are a table in the code, remade weekly on the development side; an
  event missing from it is found by item 17's health checks.
- Depends on items 5, 9, 12 and 15.
- Not known: how the page feels on a real phone with four cards open (the list of other
  events then starts about four screens down); whether the projected Normalized EPA in the
  preseason top 10 reads oddly beside the Teams page, which shows Unitless EPA for 2027.

Mockups: [home-collapsible.html](2026-12-07-community-round-1/mockups/final/home-collapsible.html)
(in season) and [home.html](2026-12-07-community-round-1/mockups/final/home.html)
(preseason and nothing listed; its other states are superseded). How the two files were
measured: [live_size.py](2026-12-07-community-round-1/evidence/home-file-sizes/live_size.py).

## 5. Team icons before team numbers

### What a user sees

Every list of teams shows each team's icon just before its number, on the same line, so
rows keep their height. The picture in item 3 shows the Teams table with icons. Today the
same table has none:

![](2026-12-07-community-round-1/images/icons-today-teams-table-desktop.png)

*Today, desktop: the Teams table filtered to California and sorted by Auto EPA.*

Team icons appear in the Teams page tables, the event page's Insights, Breakdown,
Alliances, SOS and Simulation tables, the header's search results, the team page beside the
team's name, the Compare page and the home page's team tables.
They do not appear in match rows or on the match page.

| Desktop: event Insights | Phone: event Insights |
|---|---|
| ![](2026-12-07-community-round-1/images/final-event-insights-desktop.png) | <img src="2026-12-07-community-round-1/images/final-event-insights-phone.png" width="300"> |

*Proposed, finished page: the 2026 California Northern State Championship's Insights tab
with icons, the # column (item 13), the help button and the quick links (item 9). The RPs
column is cut off at 1,280 pixels (choice 14).*

![](2026-12-07-community-round-1/images/icons-header-search-desktop.png)

*Proposed, desktop: header search results for "254" with icons; teams without an avatar
show the placeholder.*

### Why this design

- Icons help a reader find a team in a long table at a glance; in match rows six numbers
  already share a line, so icons would crowd them.
- Every page that shows icons reads them from the same **icon files**: about ten files per
  season, split by team number, each holding its teams' icons. Once a device has them, no
  page asks for an icon again until one changes, so sorting, filtering and paging never
  wait for icons and a 100-row page makes no requests for them.
- There are no files per team or per event, no icon sheets and no index of positions: one
  set of files, one way to show an icon, on every page and in the bubble chart.
- Icons load after the page's own data. If they are slow or fail, the page works with
  placeholders; you decided on Thu 12-10 that this is fine.

### Edge cases

- **No avatar**: about one team in four has none for the season; it gets the
  **placeholder**, an empty light gray square that keeps the numbers lined up.
- **White avatars**: about 3 in 100 are drawn in white for event screens (4414 HighTide
  among them); they sit on a dark gray square.
- **Which season's icon**: a page about a season shows that season's icons, or the team's
  most recent earlier one. FIRST avatars began in 2018, so earlier seasons show the 2018
  icon or the placeholder. 2027 pages show 2026 icons until teams post new ones. The search
  box shows the current season's.
- **Second robots** at offseason events, such as 604B, show their team's icon.
- **First visit in a season**: the table draws at once with placeholders and the icons
  fill in as the icon files arrive, about 3 MB in all, in the background. Later visits, to
  any page, download nothing for icons; the browser keeps each icon file for a day, then
  asks whether it changed and downloads it again only if it did.
- **An avatar changes**: the mirror rewrites only the icon file that holds that team, at
  its daily avatar fetch.

### Risks

- Downloads: about 3 MB of icon files the first time a device opens a page with icons in
  a season, whatever the page, because an event's teams are spread across all the files.
  Measured on 59 avatars from the 2026 Northern California championship: 1.1 KB a team
  with exact pixels, against 2.3 KB as TBA sends them (some carry 27 KB of attached color
  data on 0.5 KB of picture). Not known: whether 3 MB in the background is felt on a phone
  in a venue; if it is, a small file of one event's icons can be added later without
  changing the pages.
- Past seasons show placeholders until their past-season reprocess.
- Not known: how often avatars change during a season (believed rare; 65 of 65 checked
  2027 avatars were identical to 2026's).

Mockup: [event-insights.html](2026-12-07-community-round-1/mockups/final/event-insights.html).

## 6. Team icons on the bubble chart

### What a user sees

Both bubble charts, on the Teams page and the event page, draw each team as its icon
instead of a dot. A **Show team icons** checkbox below the chart is ticked by default;
clearing it draws today's light blue dots. The setting is remembered on that device
for both charts. Today the event chart draws light blue dots:

![](2026-12-07-community-round-1/images/icons-today-event-bubble-desktop.png)

*Today, desktop: the 2026 Southern California State Championship's bubble chart.*

The Teams page chart plots every team that has played, 3,666 in 2026. When more than 150
teams are on the chart, only the 150 standing out furthest on either axis are drawn as
icons, and the rest stay as light blue dots underneath; zooming in recounts. On a phone the
limit is 40 and the chart becomes square.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-teams-bubble-desktop.png) | <img src="2026-12-07-community-round-1/images/final-teams-bubble-phone.png" width="300"> |

*Proposed, finished page: the Teams page Bubble Chart tab for 2026, with its title line and
help button (item 3), icons for the standout teams and the checkbox under the chart.*

Pointing at a team, or tapping it, enlarges its icon and heads the box of values with its
icon, number and name:

![](2026-12-07-community-round-1/images/icons-event-bubble-on-desktop.png)

*Proposed, desktop: the event chart, pointing at 3476. Not drawn here: the title line, the
help button, the quick links and the "Playoff Matches" tab name (this picture still reads
"Elim Matches").*

### Why this design

- Stronger teams are drawn on top, so the teams at the top right are never hidden.
- The 150 limit keeps the Teams chart readable; thousands of icons would be a smear.
- Today's chart on a phone is 351 by 197 pixels, too short to tell icons apart; square
  fixes it.

### Edge cases

- **No avatar**: the placeholder, as in the tables.
- **Z-Axis chosen**: icon size follows it, so bigger still means more.
- **3,666 and 3,729**: the chart and the Teams table count teams that have played (3,666 in
  2026); a team page's rank card counts every team the mirror ranks (3,729), which includes
  73 ranked teams with no counted match and leaves out 10 teams with matches but no rank.

### Risks

- Not known: whether the chart library handles 150 picture markers, hover enlargement and
  zoom recount as drawn; the mockup draws them, the library was not tried. The chart uses
  each icon directly from the icon files (item 5), with no cutting out of a larger image.

Mockup: [teams-bubble.html](2026-12-07-community-round-1/mockups/final/teams-bubble.html).

## 7. NorCal and SoCal filters

### What a user sees

California became one FIRST district in 2026, with two championships: Northern (Daly City)
and Southern (Anaheim). FIRST splits teams by the county of their registered address: the
line is the northern border of San Luis Obispo, Kern and San Bernardino counties. One
person asked for the two halves as filters.

The District filter gets two entries directly under "California": **NorCal** and
**SoCal**. They stay out of the State filter, which keeps meaning the state.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/small-norcal-filter-desktop.png) | <img src="2026-12-07-community-round-1/images/small-norcal-filter-phone.png" width="300"> |

*Proposed: the District filter open on the Teams page. Not drawn here: team icons, the #
column, the help button; the finished table filtered to
NorCal is pictured in item 3.*

- **Teams page**: NorCal lists teams whose address is in NorCal, wherever they played:
  141 teams in 2026, against 150 in SoCal; together the 291 California teams that played.
  EPA Rank stays the world rank; the # column gives the place within NorCal.
- **Events page**: the California district events held in NorCal (9 of 18 in 2026).
- **Matches page**: matches at events held in NorCal, as the page already filters by event.
- **Address bar**: `?district=norcal` or `?district=socal`, so a filtered page can be
  shared.
- **Team page**: a California team gains a rank card after "California", such as "NorCal,
  out of 141"; a click opens the Teams page filtered to that half. Item 8's picture of
  team 254 shows it.

### Why this design

- "NorCal" and "SoCal" are what California teams say, they fit the phone filter box, and
  the halves mean what FIRST means: who goes to which championship.
- They sit in the District filter because they are FIRST's district rule, not places.

### Edge cases

- **2025 and earlier**: there was no California district, so NorCal, SoCal and California
  in the District filter find no team; one line under the table says "California became a
  district in 2026. For 2025 and earlier, choose California in the State filter." Choice 7.
- **292 on the California card**: the rank card counts every ranked California team, 292,
  one more than played: team 6248 has a California address and no 2026 match.
- **A team that moves** across the line changes half from the next season.
- **A team that registers after the season's table was made** is in neither half until
  the weekly check adds it: it appears under California only, and its page shows no half
  card. Every team FIRST lists has a postal code, so no team stays unplaced.
- **Offseason events in California** stay out of both halves, as they stay out of
  California.

### Risks

- **Where a team's half comes from.** Each season's assignment is fixed when the software
  is built, not worked out by the running mirror. A script reads each California team's
  postal code and coordinates from the data behind FIRST's own team search, places it by
  county, and writes a table that is checked into the code; the same for the California
  district events. FIRST lists 341 California FRC teams for 2026 and none lacks a postal
  code or coordinates, including the three teams TBA's data could not place (11024 North
  Hollywood, 9772 Winnetka, 2035 Carmel). You decided this on Thu 12-10.
- **Keeping it current.** The table is remade at season preparation. During the season a
  scheduled GitHub workflow runs the script every week and opens a pull request when a
  team or event has been added.
- FIRST's search data is the service behind its website, not a documented interface, and
  may change without notice. Only the script depends on it; the running mirror does not.
  Its answers are kept with the code so a table can be checked and remade.
- Of the 122 teams on TBA's two 2026 championship rosters (120 of them played), the county
  rule places all on the side FIRST used once the three teams above have their FIRST
  postal codes. (Checked with TBA's data for 121 of them; to be confirmed for all 122
  when the script is written.)
- Not known: whether FIRST's rule is unchanged for 2027; its document was revised
  Wed 2025-02-05 and no later edition was found. Whether FIRST's search data lists a past
  season's teams as they were then.

Mockup: [teams.html](2026-12-07-community-round-1/mockups/small/teams.html).

## 8. EPA Change for each match

You approved this item's design on Thu 12-10.

### What a user sees

One person praised Match 13 for showing how far a rating moved after each match; the
mirror already holds every team's EPA before and after every match. Today a team page's
event block lists the matches with no rating change:

![](2026-12-07-community-round-1/images/matches-team-event-today-desktop.png)

*Today, desktop: team 254 at the 2026 Northern championship.*

Each event's match table on a team page gets an **EPA Change** column, signed, one decimal:
"+13.4", "−2.6". In the event block one line gives the team's EPA when the event started
and ended: "EPA: 331.7 → 343.4 (+11.7)". The playoff heading names the team's alliance,
"Playoffs · Alliance 1". On a phone EPA Change is the value column of the phone match row.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-team-254-desktop.png) | <img src="2026-12-07-community-round-1/images/final-team-254-phone.png" width="300"> |

*Proposed, finished page: team 254 in 2026, with its icon and quick links, the NorCal rank
card (item 7), playoff names and chips (item 12) and the EPA Change column. The
ranking-point dots beside qualification scores, visible in today's picture, are left out
of the mockup; they stay as today.*

The match page gains an **EPA Change** section between Summary and Match Breakdown: the
six teams in two tables, red and blue, each with the EPA before the match, after it, and
the change. The section has no lead-in sentence; the match page's help panel says what the
change is and that playoff matches count one third as much as qualification matches. In
Playoff Match 4 all six teams lost
EPA, including the blue alliance that won, because both alliances scored about 75 points
below the 566 predicted.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-match-desktop.png) | <img src="2026-12-07-community-round-1/images/final-match-phone.png" width="300"> |

*Proposed, finished page: Playoff Match 4 at the 2026 Northern championship, with the new
title and round line (item 12), the help button and the EPA Change section. The match
breakdown below it is unchanged.*

### Why this design

- Gains are green and losses amber, with a sign for anyone who cannot tell the colors
  apart; red is not used because on this site red means the red alliance.
- The event's Qual Matches and Playoff Matches tabs do not get the column: six numbers per
  row would not fit a phone, and the match page is one tap away.

### Edge cases

| Case | EPA Change shows |
|---|---|
| Match not yet played | A dash |
| Playoff match | A smaller change: a playoff match moves EPA one third as much, and does not move the ranking-point parts |
| A whole alliance disqualified in a playoff match, or a match whose points all came from fouls | 0.0: the site does not update EPA from such matches |
| A fourth robot in seasons where one played | A dash: only three robots per side are rated |
| Offseason event | The change to that event's own EPA. Nothing on the page says so; the help panel explains that an offseason event has its own EPA and does not move the season EPA |
| 2002 to 2015 | The change in total EPA |

![](2026-12-07-community-round-1/images/matches-team-offseason-proposed-desktop.png)

*Proposed, desktop: 254 at Chezy Champs 2026, where its event EPA went from 327.8 to 301.0.
Not drawn here: the Record line, which item 15 adds to offseason events, and the
ranking-point dots, which stay. In the Team perspective the cell is green when 254's
alliance won and red when it lost, whatever was predicted.*

### Risks

- None beyond its dependencies: item 12 for the phone match row and "Playoffs · Alliance
  1", item 15 for the Record line at offseason events.

Mockup: [team-254.html](2026-12-07-community-round-1/mockups/final/team-254.html).

## 9. Event quick links

### What a user sees

Two people praised Match 13's event links to TBA, FIRST and the YouTube playlist. Today an
event title has a bare TBA icon, and a purple Twitch icon while the event's status says
Ongoing.

![](2026-12-07-community-round-1/images/matches-event-links-today-desktop.png)

*Today, desktop: the 2026 Northern championship's title.*

Beside the event title, up to three quick links, each an icon with no word beside it:

1. **The Blue Alliance's logo**: the event on The Blue Alliance. Always shown.
2. **The FIRST logo**: the event on FIRST's official results site, whenever TBA gives the
   event a FIRST code (choice 8).
3. **A camera**: the webcast. While the event is being played, TBA's GameDay viewer, with
   a green dot on the icon; after the event, the YouTube recording of the last day, when
   the playoffs were played.

Each icon names itself on hover and to a screen reader ("The Blue Alliance", "FIRST",
"Webcast"). You chose icons without words, and the FIRST logo, on Thu 12-10.

A link that does not exist is left out, not grayed. The five cases, top to bottom: a
finished official event, the same event while being played, a previous season's offseason
event being played on Tue 12-08, an offseason event with no FIRST code, and a 2019 event
that streamed on Twitch.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/matches-event-links-proposed-desktop.png) | <img src="2026-12-07-community-round-1/images/matches-event-links-proposed-phone.png" width="300"> |

*Proposed: five event titles with their quick links. The fourth band reads "Offseason
event with no page on FIRST's site (2026 Chezy Champs): the FIRST link is left out"; in
fact TBA has no FIRST code for Chezy Champs, so the link is left out under either option of
choice 8.*

The team page gets the matching pair, The Blue Alliance's logo and the FIRST logo, beside
the team's name and icon; item 8's picture of team 254 shows them.

There is no YouTube playlist link: TBA does not publish match playlists, so there is no
source for one. Each match's own video stays on its match page.

### Why this design

- Icons alone, as on the site today, where the TBA link is already a bare logo; the two
  logos are known to every FRC reader and the camera is a common sign for video.
- The live link follows the event's dates, not its status, so a finished event whose status
  never closed shows no live link, and a previous season's offseason event in December keeps
  its live link.

### Edge cases

- **Webcast after an event** is left out for events that streamed only on Twitch, which
  deletes recordings after weeks; most events before 2023 did. It is also left out for
  events with no webcast.
- **FIRST team pages** exist from 2015 on; for 2002 to 2014 FIRST sends the reader to a
  search page, so the team FIRST link is shown from 2015.
- **Second robots** such as 604B are not teams at FIRST and get no FIRST link.
- **A recording that was made private**: the link opens YouTube's notice; 15 of 16 sampled
  last-day recordings of 2026 were public.

### Risks

- Not known: how long Twitch keeps recordings (believed 7 to 60 days).
- The FIRST logo is FIRST's trademark. You confirmed on Thu 12-10 that this use is within
  FIRST's brand guidelines for use affiliated with teams.

Mockup: [event-header.html](2026-12-07-community-round-1/mockups/matches/event-header.html).

## 10. Record leaderboards

**Deferred on Thu 12-10: not in this round, and not reviewed.** The design below stays as
it was written, for a later round. In this item, a **board** is one record leaderboard on
the Records page; boards sit in three **board groups**; the **All records view** shows
the holder of every record.

### What a user sees

Ten people on Chief Delphi asked for or praised record leaderboards on two other sites.
Today the mirror has six record boards, all about single matches, stacked in the
Noteworthy tab of the Matches page; on a phone each is a wide table that shows the red
alliance and hides the rest.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/records-today-desktop.png) | <img src="2026-12-07-community-round-1/images/records-today-phone.png" width="300"> |

*Today: the Noteworthy tab for 2026.*

The design adds twelve boards, for 18 in all, on their own **Records** page, linked in the
header between Matches and Misc and in the phone menu. "Win rate" means wins plus half of
ties, divided by matches played; "season" means every official event of the year, without
offseason events.

| Board group | Board | What it ranks |
|---|---|---|
| Match records | Highest scores | Alliances by score without the other side's foul points (full score before 2016); each match once |
| | Highest combined scores | Matches by both scores added, without foul points |
| | Highest losing scores | Matches with a winner, by the loser's full score |
| | Highest auto, teleop, endgame scores | Most points one alliance scored in that period (2016 on) |
| | Biggest upsets | Matches won by the alliance the site gave the lowest chance; the value is that chance |
| | Biggest blowouts | Matches by winning margin |
| | Closest playoff finishes | Playoff matches by smallest winning margin; a tie decided by the tiebreaker is 0 |
| Team records | Best records | Teams with at least 12 matches, by win rate |
| | Win rate against expectation | Among the top quarter of teams by EPA with at least 12 matches, the gap between win rate and the win rate the site's predictions expected; Above and Below sides |
| | Win streaks | Longest run of wins in a row, across events, in play order |
| | Most matches played | Matches played |
| | EPA leaders | Current EPA in one part of the game: Auto, Teleop, Endgame or a bonus ranking point |
| Event and region records | Most unpredictable events | Events with at least 50 matches by how often the site picked the winner, lowest first |
| | Best team of each region | Each US state, Canadian province and other country by its highest-rated team |
| | Strongest countries | Countries with at least 8 teams by the average EPA of their best 8 |
| | Districts against regionals | Each district, and all regional teams as one row, by median EPA |

Matches with a disqualified team are left out of Biggest upsets, Biggest blowouts and
Closest playoff finishes: a disqualified alliance scores nothing, and its loss says nothing
about the prediction.

Opening Records shows the **All records view**: one card per board under its board group,
naming the board and showing the record holder with the value in a green box. A card
carries no sentence saying what the board measures; the help panel does. Tapping a card opens the board. The view covers the whole season;
week and region choices belong to the boards. It has one help button, at "Match records".

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-records-entry-desktop.png) | <img src="2026-12-07-community-round-1/images/final-records-entry-phone.png" width="300"> |

*Proposed, finished page: the All records view for 2026. The phone picture shows the first
screens.*

On a computer four tabs sit under the title (All records and the three board groups); a
board group tab opens its first board and shows a row of board buttons. On a phone one
drop-down list replaces them:

<img src="2026-12-07-community-round-1/images/records-picker-phone.png" width="300">

*Proposed, phone: the board list open.*

A board shows its title with the help button at the right; a Show More button beside the
title on a computer and under the table on a phone grows it from 10 rows to 30; a line says
how many rows are shown ("Showing 10 of 30."). What a board ranks, and its exact rules, are
in the board's help panel, not on the page. Strongest
countries and Districts against regionals show every row; Best team of each region shows
10 regions and a "Show all 87" button (87 regions in 2026).

A match board keeps today's Noteworthy table on a computer, with the record value in a
green column on the left and each event named by its code, as today ("2026micmp1 Quals
74"); in Biggest upsets every Win Pred cell is red because on every row the site's pick
lost. On a phone each record is a heading with its place and the event's name, over one
phone match row whose value column holds the record.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-records-upsets-desktop.png) | <img src="2026-12-07-community-round-1/images/final-records-upsets-phone.png" width="300"> |

*Proposed, finished page: Biggest upsets, 2026, led by Qual 74 of the Michigan
championship's DTE Energy Foundation Division, won 201 to 89 by an alliance given 1.0%.*

A team board uses the Teams table look: place, icon and number, name, EPA in a colored
box, then the board's own columns. On a phone a row shows place, icon and number, name and
record, the board's figures in lighter type, and the value in a green box.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-records-luck-desktop.png) | <img src="2026-12-07-community-round-1/images/final-records-luck-phone.png" width="300"> |

*Proposed, finished page: Win rate against expectation, Above side, 2026. The first column
is the board's place; the mockup heads it "#", and it ships headed "Place" so it is not
taken for the # column. 5584 won all 15 of its matches where the predictions added up to
about 75%; Extra Wins is the gap in matches, 3.7.*

Event boards use the same look with the event name as a link. On the All records view every
record value sits in a green box; on Most unpredictable events' own board the accuracy box
is red, because each event there is below the season's usual accuracy.

Every board has its own address that keeps the year, week and region, such as
`statbotics.popcornpenguins.com/records/biggest-upsets?year=2026&week=3`, so a shared link
opens exactly what the sender saw.

**What loads from prepared files and what asks the mirror's server.** These load from
prepared files: the All records view, every board in its default view for a season, a team
or event board narrowed by region, the Offseason lists of Best records and Most matches
played, and All time. A match board with a week, region or Comp Level chosen asks the
mirror's server, as the filtered Noteworthy tab does today. The mirror's server normally
answers in about half a second, and in 30 to 75 seconds while the mirror is in the middle
of a refresh, which is most of
the time while an event of the live seasons is being played (measured Mon 12-07 and
Tue 12-08). Past seasons' boards load from prepared files only after item 16. The filtered match
boards are one of item 16's two exceptions.

### Why this design

- One board at a time, with the All records view first: 18 boards on one long page would be
  too much to scroll, and the All records view shows every record without opening anything.
- The top-quarter limit on Win rate against expectation keeps the board about teams people
  watch; without it both ends fill with teams whose expected win rate comes from their
  partners. In 2026 the limit is an EPA of 80.5, reached by 775 teams.
- Filters that do not apply to the open board are hidden rather than shown and ignored. On
  match and event boards a region means where the event was held; on team boards, the
  team's home. The full table is in
  [records.md, scope controls](2026-12-07-community-round-1/notes/records.md#scope-controls).
- Offseason matches count only when Week is set to Offseason, as today. All time (choice
  10) ranks whole team histories on the three boards whose numbers mean the same in every
  game, and a win streak may cross seasons.

### Edge cases

- **A season not started**: cards and boards say "No matches played yet in 2027"; team
  boards with a 12-match minimum say they are empty until a team reaches it.
- **During an event weekend**: boards show the standing at the last refresh; a win streak
  still going is marked "running".
- **Few rows**: a narrow scope shows what there is and hides Show More.
- **Long names**: in full on a computer; ending in "…" on a phone.
- **Before 2016**: score boards use full scores; the auto, teleop and endgame boards are not
  offered; EPA leaders offers only the parts that year's game had.
- **Ties**: neither an upset nor a blowout, not a losing score; half a win; ends a streak.

### Risks

- A filtered match board during an event weekend can take 30 to 75 seconds. Week-by-week
  views of match boards are a common use, so this is a slow path a user will meet. It
  lasts until the mirror's server and the refresh stop sharing one process (problem 8
  under "Problems found on the way"); your planned continuous refresh during event
  weekends would keep the mirror's server busy more of the time.
- Every board's rule lives on the mirror's server, so a board, its card on the All records view and
  a filtered view always agree.
- Not known: whether Biggest upsets and Win rate against expectation match what the site
  predicted live; predictions are recomputed whenever results change, and a later
  correction to an old result can shift them.

Mockup: [records-entry.html](2026-12-07-community-round-1/mockups/final/records-entry.html).

## 11. The Events page shows up to 50 events

You approved this item's design on Thu 12-10.

### What a user sees

Today each event group shows 8 summary cards and a "Show More" button, and only one event
group can be open at a time.

![](2026-12-07-community-round-1/images/small-events-today-desktop.png)

*Today, desktop: the 2027 Events page on Mon 12-07, one event group of 224.*

- Each event group shows up to 50 events; one of 50 or fewer shows all and has no button.
- **Order**: Ongoing as today (events playing matches first, then the strongest field),
  Upcoming soonest first, and **Completed most recent first**, so in April a reader sees
  last weekend rather than week 1.
- **Ongoing** means being played: the event's dates, in its own time zone, include today.
- **The jump list** under the filters ("Ongoing (38)", "Upcoming (239)", "Completed (63)")
  moves the page to each event group; it appears when two or more are on the page.
- **An event group of more than 50** has a "Show all 239" button beside its heading and
  again under its fiftieth event, beside "Showing 50 of 239 upcoming events"; after a click
  both read "Show first 50". Each event group opens and closes on its own.
- On a phone a summary card is as tall as its text, about a quarter shorter than today.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-events-desktop.png) | <img src="2026-12-07-community-round-1/images/final-events-phone.png" width="300"> |

*Proposed, finished page: the 2026 Events page as on Sat 03-21, with the jump list, the
help button and "Playoffs Ongoing" on summary cards.*

![](2026-12-07-community-round-1/images/small-events-group-end-desktop.png)

*Proposed, desktop: the end of the Upcoming group and the start of Completed, with both
Show all buttons.*

### Why this design

- On Sat 2026-03-21 there were 38 events being played, 239 to come and 63 finished. Ongoing
  never passes 50 (the most on any day of 2026 or 2027 was 41); with a week chosen no event
  group passes 50. Without a filter, Upcoming and Completed pass 50 for most of the season,
  which is where the new order and the second button matter.
- Ongoing follows each event's own dates, the same rule as the home page's events being played,
  so the two pages never disagree on the evening of an event's last day.

### Edge cases

- **No events**: "No Events Found", as today.
- **One event group only**: no jump list; 50 cards and "Show all 224".
- **Long names**: cut at 45 characters, as today. **Old seasons**: all Completed, the 50
  most recent, then the button.
- **Page length** on a busy Saturday: 138 cards, about seven screens on a computer and 24 on
  a phone; the jump list and the second button are there so nobody scrolls all of it.
- The Table tab is unchanged.

### Risks

- Nothing new to download: the page already loads every event of the year.
- Not known: how long 138 cards take to draw on a real phone.

Mockup: [events.html](2026-12-07-community-round-1/mockups/final/events.html).

## 12. Playoff matches named and grouped as TBA does

You approved this item's design on Thu 12-10. Choices 11, 12 and 13 are decided
as recommended.

### What a user sees

The event tab "Elim Matches" is renamed **Playoff Matches**. Matches are named as TBA names
them, which are the numbers FIRST announces in the venue, and grouped under round
headings. One person asked for the alliance number on playoff matches.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/matches-playoff-tab-today-desktop.png) | <img src="2026-12-07-community-round-1/images/matches-playoff-tab-today-phone.png" width="300"> |

*Today: the Elim Matches tab at the 2026 Northern championship. On a phone the blue
alliance and the scores are cut off.*

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-event-playoffs-desktop.png) | <img src="2026-12-07-community-round-1/images/final-event-playoffs-phone.png" width="300"> |

*Proposed, finished page: the Playoff Matches tab after the event, with the help button and
quick links. Look at the round headings and the alliance chips. The Round 1 heading ships
in the form of the others, "Round 1 · Upper bracket · loser moves to the lower bracket".*

- **Names**: "Semis 4-1" becomes **Playoff Match 4**; "Finals 1-2" becomes **Finals 2**.
- **Round headings**, in play order: "Round 1 · Upper bracket · loser moves to the lower
  bracket"; "Round 2 · Lower bracket · loser is eliminated"; "Round 2 · Upper bracket ·
  loser moves to the lower bracket"; "Round 3 · Lower bracket · loser is eliminated";
  "Round 4 · Upper bracket final · winner goes to the Finals"; "Round 4 · Lower bracket ·
  loser is eliminated"; "Round 5 · Lower bracket final · winner goes to the Finals";
  "Finals · best of three". The **upper bracket** and **lower bracket** are the two halves
  of the double-elimination bracket: losing in the upper drops an alliance to the lower;
  losing in the lower eliminates it.
- **Alliance chips**: each side starts with its chip, "A3" against "A6"; pointing at one, or
  a screen reader, gives "Alliance 3".
- **Order**: within a round, matches are listed by series, so a best-of-three stays
  together.
- Everything else stays: video icon, bold winners, scores, score predictions, the win
  prediction cell, the accuracy line.

The same names appear everywhere on the website a playoff match does: the team page, the
match page title and the browser tab ("Playoff Match 4 - 2026 FIRST California Northern
State Championship - Statbotics"), the Noteworthy tab ("2026cancmp Playoff Match 4"),
Upcoming matches and the home page. The Comp Level filter's "Elims Only" becomes "Playoffs
Only". Qualification matches keep their names ("Quals 13"). Under choice 13, as decided,
the API keeps today's names.

The match page title becomes the match name, with the event under it and a line saying the
round, bracket half and which alliance is on each side; the arrows step through playoff
matches in play order. Item 8 pictures it; today it reads:

![](2026-12-07-community-round-1/images/matches-match-page-today-desktop.png)

*Today, desktop: the match page for the same match, titled "Semis 4 Match 1".*

**The phone match row.** Every match table on a phone draws each match as one row two
lines tall, red on top and blue below: the match name on the left, wrapping to two lines;
the alliance chip (playoffs only) and three team numbers on each line; the two scores
beside their alliances, the winner's in bold; and one win prediction cell spanning both
lines, the predicted winner above its chance ("Red 99%"; "Win 97%" on a team page). At most
one value column may follow, such as EPA Change on a team page. A header row names the columns, and gray group headings separate rounds.
Before a match is played, the Scores column shows its predicted start time. The video icon
and predicted scores are left out; both are on the match page. Every proposed phone picture
of a match table in this document draws this row, except where its caption says how it
differs; the home page's event cards use it at every width.

**The win prediction cell's color.** White until the match is played. Then, on event tabs,
the Matches page, the home page and a team page in the "Predicted Winner"
perspective: green when the predicted winner won, red when it lost. On a team page in the
"Team" perspective, the default: the cell shows the team's own chance ("Lose 1%") and turns
green when the team's alliance won and red when it lost, whatever was predicted. A tie is
red under both. A check mark joins green and a cross joins red (choice 12).

**The 4-alliance bracket**, played in 2026 by the Michigan championship finals and 15
offseason events: Round 1 is Alliance 1 against 4 and 2 against 3; Round 2 is the upper
bracket final (the two winners, winner to the Finals) and a lower bracket match (the two
losers, loser eliminated); Round 3 is the lower bracket final; then the Finals.

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/matches-playoff-tab-4-alliance-desktop.png) | <img src="2026-12-07-community-round-1/images/matches-playoff-tab-4-alliance-phone.png" width="300"> |

*Proposed: the 2026 FIRST Chance offseason event, as played. Not drawn here: the help
button.*

**Events whose alliances are divisions**: Einstein and the Michigan, New England, Ontario
and Texas championship finals. Chips show the division's first three letters, "DAL"
against "NEW", the letters FIRST uses for Einstein divisions; pointing at one gives "Daly".
The bracket is the 8-alliance one at Einstein and the 4-alliance one at Michigan, in TBA's
order. The match page says "Red: Daly vs Blue: Newton"; a team page heads the rows
"Playoffs · Daly".

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/matches-division-playoffs-desktop.png) | <img src="2026-12-07-community-round-1/images/matches-division-playoffs-phone.png" width="300"> |

*Proposed: Einstein 2026's Playoff Matches tab. Not drawn here: the help button.*

New England, Ontario and Texas play only a best-of-three final between two divisions: one
heading, "Finals · best of three, Newsom against Burns", and no rounds.

![](2026-12-07-community-round-1/images/matches-division-finals-desktop.png)

*Proposed, desktop: the 2026 New England District Championship finals. Not drawn here: the
help button.*

**Older seasons** keep TBA's names for their own format, so a match has the same name on
both sites: "Quarters 2 Match 1", "Semis 1 Match 2" and "Finals 1" from 2002 to 2022;
"Quarters 1" to "Semis 6" for 2015's average-score playoffs; "Round Robin Match 7" for the
round-robin Einsteins of 2017 to 2019 and 2022. The full table of formats is in
[matches.md, older seasons and every format](2026-12-07-community-round-1/notes/matches.md#older-seasons-and-every-format).

| Desktop | Phone |
|---|---|
| ![](2026-12-07-community-round-1/images/matches-playoff-tab-2019-desktop.png) | <img src="2026-12-07-community-round-1/images/matches-playoff-tab-2019-phone.png" width="300"> |

*Proposed: the 2019 Silicon Valley Regional, a best-of-three bracket. Not drawn here: the
help button.*

### Why this design

- TBA's names are the ones announced in the venue, so a student can match what they hear
  to what they read.
- TBA lists rounds only; the bracket half and what is at stake are added because "can my
  team still play" is the question people in the stands ask.
- Round-robin Einstein is the one place the design departs from TBA, which calls those
  matches "Semis 1 Match 7"; "Round Robin Match 7" says what the match is.
- One phone row for every match table (choice 11) fixes the cut-off blue alliance on the
  most-visited broken table, the team page, and keeps one look.

### Edge cases

- **Alliance chips** appear wherever TBA has alliances, from 2010 on; 2002 to 2009 show no
  chips.
- **Two divisions sharing three letters**: the chips take as many letters as needed to
  differ.
- **Einstein's fourth robot** did not play; its EPA shows a dash.
- **Old links** to the Elim Matches tab open the Playoff Matches tab.

### Risks

- Past seasons get the new names, chips and headings only after the past-season reprocess;
  until then they show today's names.
- Under choice 13, as decided, the website and the API name playoff matches
  differently, one more rule to keep.
- Not known: whether FIRST calls finals 4 to 6 "overtime" (taken from TBA's code); how the
  phone match row feels under a thumb on a real phone; every phone picture comes from a
  desktop browser narrowed to 390 pixels.

Mockup: [event-playoffs.html](2026-12-07-community-round-1/mockups/final/event-playoffs.html).

## 13. A rank column that follows the sort and filter

You approved this item's design on Thu 12-10. Choice 14 is decided as recommended.

### What a user sees

Three people asked for a rank number that follows the current sort and filter. Team tables
get a first column headed **#** that counts 1, 2, 3 down the table in the order the rows
are shown, after the page's filters. A user who filters the Teams page to NorCal and sorts
by Auto EPA reads "7" beside their team and can say "we are 7th in auto in NorCal". Item 3's
first picture shows it; item 5 shows the same table today without it.

- **Look**: gray numbers in a lighter size, like a spreadsheet's row count; the heading
  cannot be clicked; pointing at it shows "Position in this list as sorted and filtered".
  EPA Rank stays the world rank, and Rank on the event page the official ranking.
- **Sorting** renumbers from 1; low to high counts from the lowest. With no sort, the
  column follows the table's normal order.
- **Ties** share a number and skip the next: 46, 47, 47, 49, so a user can say "tied 47th".
- **Paging**: the fifth page of ten shows 41 to 50.
- **Filters** (Country, State, District, the eye button) decide which teams count.
- **Search** narrows the rows but does not renumber, so a user can find their team and read
  its position at once.
- **CSV download** starts with a # column and lists rows in the order shown, all pages;
  today it ignores the sort.

| Desktop: searching "Penguin" keeps each team's position | Phone: page 5, a tie at 47 |
|---|---|
| ![](2026-12-07-community-round-1/images/icons-teams-search-desktop.png) | <img src="2026-12-07-community-round-1/images/icons-teams-table-phone.png" width="300"> |

*Proposed: the Teams table filtered to California, sorted by Auto EPA. Not drawn here: the
help button.*

**Which tables**: the Teams page Insights and Breakdown tables; the event page Insights,
Breakdown, SOS and Simulation tables. Not the Alliances table (its rows are numbered
alliances), match tables or
the Events page table.

### Why this design

- A separate, quiet column keeps the two existing ranks meaning what they mean today.
- Search does not renumber because the reason to search is to read your own position.

### Edge cases

- **On a phone** the column widens a table that already scrolls sideways inside itself; the
  page does not get wider.
- **The event Insights table at 1,280 pixels** no longer fits with the # column and icons:
  its last column, RPs, goes under the table's own sideways scroll (item 5's picture;
  choice 14).

### Risks

- None beyond choice 14.

Mockup: [teams-insights.html](2026-12-07-community-round-1/mockups/final/teams-insights.html).

## 14. Team colors on the bubble chart

**Dropped on Thu 12-10.** You decided not to do this: team colors duplicate the team
icons, which the round does add (items 5 and 6). With **Show team icons** cleared, both
bubble charts draw today's light blue dots. Nothing is read from FRC Colors, and no credit
line appears. The item keeps its number so that the other items keep theirs.

## 15. Win-loss records at offseason events

You confirmed on Thu 12-10 that this fix is in the round. Choice 16 is decided: the fix
includes ranks.

### What a user sees

Today every team at an offseason event shows a record of 0-0-0, a Ranking Score of 0.00 and
0 ranking points on the event page, and the team page's event block for that event has no
Record line. After the fix the event's pages show each team's real record, Ranking Score
and ranking points there, as at an official event, and the team page's event block gains
its Record line. The pictures show the FIRST Israel Off Season at 00:49 on Tue 12-08, while
it was being played.

| Today, desktop | Today, phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-isios-today-desktop.png) | <img src="2026-12-07-community-round-1/images/final-isios-today-phone.png" width="300"> |

*Today: the event's Insights tab, every Record 0-0-0 and every RPs 0. The phone is scrolled
to the Record column.*

| Proposed, desktop | Proposed, phone |
|---|---|
| ![](2026-12-07-community-round-1/images/final-isios-proposed-desktop.png) | <img src="2026-12-07-community-round-1/images/final-isios-proposed-phone.png" width="300"> |

*Proposed, finished page, the same moment: real records and Ranking Score, with icons, the
# column, the help button, and the TBA and live Webcast links (no FIRST link: TBA has no
FIRST code for this event). On the desktop picture the RPs column is cut off at the right
edge (choice 14); the phone picture shows it. The Rank column follows TBA's ranking, which
differs from today's (choice 16). The figures were filled from TBA at 00:50; the recorded
source is TBA's rankings at 01:23, 33 minutes and one more match per team later
([rankings-20261208T012324.json](2026-12-07-community-round-1/evidence/tba-2026isios/rankings-20261208T012324.json)).*

What does not change: a team's season record, season EPA and season rank still leave out
offseason matches, because those events often change the rules.

### Edge cases

- **Offseason events of the current season** show real records on the home page too.
- **Past seasons' offseason events** show real records after the past-season reprocess.

### Risks

- Confirmed: the record reads 0-0-0 because the mirror leaves offseason matches out when it
  counts an event's records (read in the code and seen on the live site). Believed, not
  confirmed: Ranking Score and RPs read 0 for the same reason, since they are computed from
  the same count.
- Items 4 and 8 depend on this item.

Mockup: [event-isios.html](2026-12-07-community-round-1/mockups/final/event-isios.html).

## 16. Pages read only static files

**The rule.** A page of the site shows only what it reads from static files that
Cloudflare serves. No page asks the mirror's server for data, and no page has a fallback.
A file that is missing is a defect: the page says the data could not be
loaded, and a test or a check fails.

You set this rule on Thu 12-10 as a core tenet of how the mirror is built, for two
reasons. Speed: a file from Cloudflare arrives in about a tenth of a second however busy
the mirror's server is. Cost: if the site gets used, the mirror cannot afford to run code on a
server for each page a visitor opens. That covers Cloudflare's own metered code as much
as the mirror's server: no Cloudflare Worker runs on a request a page makes. The rule is
written into the repository's instructions, so every later design starts from it. The
public API is not a page and is outside the rule: it stays as it is, on the mirror's
server, which also keeps running the rebuild.

### What a user sees

Nothing on a page changes except how long it takes, and that the time no longer depends on
what the mirror's server is doing.

Measured on Thu 12-10 at about 22:46 PT, loading 20 pages in a browser with the mirror's
server idle and no event being played:

| | Today | After this item |
|---|---|---|
| The page itself (its HTML) | Every one of 20 page views ran the site's server: 0.14 to 0.27 s, 1.1 s when the site's server had to start | A plain file hosted by Cloudflare; the site's server is retired |
| Cloudflare Workers run for one page view | About 55 (measured Sun 2026-09-20): a Worker runs on every request to the site and to the prepared files, even when Cloudflare already holds the file | None |
| Pages that asked the mirror's server for data | 7 of 20: the Teams page of 2026, 2025 and 2019, and the 2019 Events, event, team and match pages. 0.2 to 2.5 s with the mirror's server idle; 30 to 75 s while it refreshes (the 2025 Teams page took 75 and 46 seconds at 11:58 PM on Mon 12-07, during the FIRST Israel Off Season) | None, apart from the two exceptions below |
| Prepared files | Cloudflare serves them in about 0.1 s once it holds a copy | The same |
| The site index every page reads first | 441 KB, 128 KB compressed, re-read every minute by every open page | About 11 KB compressed |

A page whose file is missing shows one short status line, "Could not load this page's
data", where today it would wait for the mirror's server.

### What changes

1. **The fallback is removed.** Every read a page makes is a read of a static file. The
   mirror's server's address leaves the site's code, apart from the two exceptions and
   the API page's examples.
2. **Every season has its files.** Every season from 2002 to 2026 is reprocessed, so that
   its prepared files, its Noteworthy file included, are where the site looks (today 2017
   to 2024 have none there). The 2026 Noteworthy tables, 1 MB and 3 seconds from the
   mirror's server today, become one file. The
   Events page reads the file that already exists for each past season. The Teams page of a
   past season reads the season's full list directly; the separate file of the top 100
   teams is kept for the current season only, where it has always existed.
3. **The site becomes plain files hosted by Cloudflare.** The site is built into plain
   files (HTML, scripts, styles: 8.6 MB) and Cloudflare hosts them directly. The site's
   server at Google is retired. The HTML of each kind of page is the same for every
   address of that kind (the 2026 and 2019 event pages are identical byte for byte), so
   four rules map every event, team, team season and match address to its one file. Tried
   on Thu 12-10: the site builds as plain files with a one-line change of setting, and the
   home, Teams, event, team, team season and match pages loaded their data from those
   files without the site's server.
4. **The prepared files move to Cloudflare's storage.** The rebuild writes them
   there, and Cloudflare serves them at a new address, data-statbotics.popcornpenguins.com.
   The address the prepared files have today keeps working unchanged, for pages already
   open and for other readers. The
   rebuild's own working files stay at Google.
5. **No Worker on any request a page makes.** The two Workers that front the site and the
   prepared files today exist only to rewrite an address, and Cloudflare bills each run
   even for a file it already holds. Hosting the files at Cloudflare needs no rewrite, so
   both come off. The API keeps its Worker.
6. **The site index is split by how often its parts change.** Of its 9,252 entries, 8,525
   are one per team and matter only to that team's page. They leave the index that every
   page reads. What remains is 727 entries, 42 KB, about 11 KB compressed. A team's page reads
   the part that holds its team, split by team number as the icon files are (item 5).
   Past seasons need no index: their files sit at addresses a page works out by itself.

### The two exceptions

The filtered Noteworthy tab and the filtered Upcoming Matches tab keep asking the
mirror's server, exactly as they do today, because each filter combination is computed on
request:

- **Noteworthy with a week, region or Comp Level chosen**, in any season.
- **Upcoming Matches with a filter chosen.**

Unfiltered, both read static files. The exceptions are a list of two in the site's code,
and a test fails if a third is added. Removing them is not in this round.

### The guards that keep the fallback from coming back

| Guard | When it runs | What it stops |
|---|---|---|
| The site's code may name the mirror's server's address only in the exceptions list and the API page | Tests, before a merge | A new read that goes to the mirror's server |
| The exceptions list has exactly two entries | Tests, before a merge | A third exception |
| Every read a page can make is tested against static files with no server at all, and only the site's one data module may make a request | Tests, before a merge | A read that needs the mirror's server to return its data |
| One list says which files each kind of page reads, for each kind of season. The rebuild's tests check that it writes every file on the list; the tests of the reads use the same list | Tests, before a merge | A page reading a file that nothing writes, which is how every gap of 2026 arose |
| The check at the end of every ship opens one page of each kind, for the live seasons and three past ones, and fails if any request the page made went to the mirror's server, or was answered by a Worker | Every ship | A gap in the real files; a Worker or a server that has crept back into a page's path |

None of the guards adds a manual step to shipping, and the tests reach nothing outside
the container. The site has no tests that draw a page in a browser today and this round
adds none: the tests cover every read, and the check at the end of a ship covers the
real pages.

### Edge cases

- **The order of the rollout.** Until a season is reprocessed, its pages would show the
  status line without the fallback, so the round ships twice:
  1. **Ship 1** carries everything in the round except the removal of the fallback and
     the move to Cloudflare hosting. The fallback still exists after ship 1.
  2. **Then** the current season is reprocessed, then every season from 2002 to 2026;
     each run writes that season's prepared files, its Noteworthy file included. The
     rebuild writes prepared files to Cloudflare's storage alongside Google's, and the
     files that existed before are copied there once.
  3. **Ship 2** removes the fallback. The site is served as plain files hosted by
     Cloudflare, the prepared files are served from Cloudflare's storage, and the Workers
     come off the site and prepared-file addresses. The site's server, the old copies of
     the files at Google and the two Workers are kept, unused, until you confirm they can
     be deleted, so ship 2 can be undone.
- **A match that is not in its event's file** shows the site's "not found" state. Today
  it asks the mirror's server.
- **The event page's signal to the mirror's server** that someone is watching an event is
  removed. It ran the mirror's server and a Worker on every event page a visitor opened. The refresh no
  longer needs it: it runs every five minutes while events are being played (choice 5).
- **The old addresses** at iterativerefinement.com keep their Workers. They carry little
  traffic: the old site address redirects, and the old API and prepared-file addresses
  answer from the new home.
- **Rolling back a ship**: Cloudflare keeps the previous build of the site, so going back
  is choosing it again.
- **Team photos** still come from The Blue Alliance, which is not the mirror's server
  ("Problems found on the way", number 7).
- **A visitor with the old site open across a ship** keeps the old scripts until the next
  page load, as today.

### Risks

- **Where the rebuild writes.** The rebuild writes the prepared files to Google's storage
  today and reads some of them back. Writing the site's files to Cloudflare's storage is a
  change at the heart of the rebuild, and each refresh's files must still become visible
  to pages all at once: the site index is written last.
- **Cloudflare's hosting and storage are new outside systems for the mirror.** Both were
  tried on the real account on Thu 12-10
  ([calibration run](2026-12-07-community-round-1/evidence/cloudflare-calibration.md)):
  200 requests to the site hosted as plain files billed no Worker run, every kind of page
  loaded from it, and stored files were served from Cloudflare's cache. Two things the run
  changed: stored files are cached only if their names end in a known extension, so they
  are named `.bin`; and Cloudflare stretches the site index's one minute to four hours in
  the browser, so a page asks "has it changed?" each time it reads the index, which
  Cloudflare answers without sending the file.
- **What it costs is not measured.** Cloudflare's storage has a free allowance and bills
  beyond it. Whether a read answered from Cloudflare's cache counts as a storage read is
  not stated by Cloudflare. How much the mirror keeps and writes in a month has not been
  measured.
- **Reprocessing 2017 to 2024** has no saved copy of The Blue Alliance's answers for those
  seasons, so each run reads them from The Blue Alliance again. How long each takes is
  not measured.
- **Removing the fallback turns a slow page into a page with no data** wherever a file is
  missing. That is the intent: the guards are there so that it is met in a test and not by
  a visitor.
- **The rebuild's key to Cloudflare's storage is wider than it should be.** The mirror's
  Cloudflare access cannot create a key limited to one storage bucket, so the rebuild
  writes with a storage key made from the mirror's existing Cloudflare access. It works
  only for storage, not for the rest of Cloudflare, but it reaches every storage bucket in
  the account, including PenguinSlicer's two. Replacing it with a key limited to the
  mirror's bucket is one step for you in Cloudflare's dashboard, and the first thing to do
  after this round ships. Hosting needed no new access.

## 17. Knowing when the data is wrong

Item 16 removes the way a missing file could go unseen. What is left are faults in the
data itself, which no page can show: an event stuck "Ongoing", a record that stays 0-0-0.

### How the site came to be slow without anyone knowing

You asked this on learning of the missing files. The short answer is that nothing in the
design or in the way the mirror is built made a slow page impossible, or even visible:

- **Reading a static file was an option on each read, not a property of a page.** Every
  read went through one function that asked the mirror's server whenever a file was
  absent, so a page that named a file nothing wrote still worked.
- **No test failed when a page asked the mirror's server.** Tests ran with the fallback in place.
- **Designs accepted the fallback as a normal state.** The design for the previous season
  after the rollover (Tue 2026-11-24) removed two files on purpose, and a test asserted
  the removal.
- **Nothing tied the files pages read to the files the rebuild writes.**
- **It was slow only sometimes**: half a second with the mirror's server idle, 30 to 75 seconds
  while it refreshed.

Item 16 answers each of these. The dated account of which change removed which file is in
[silent-degradation.md](2026-12-07-community-round-1/notes/silent-degradation.md).

### What a user sees

Nothing on the site. You see a failing test before a merge, a failed health check on the
mirror's server's status page, and, under choice 17, an email.

| Change | What you see | Would have caught | Risk |
|---|---|---|---|
| The rollover to a new season and the close of the previous season's window, rehearsed in tests at three dates | A failing test | The files removed at the rollover; events stuck "Ongoing"; a running previous-season event missing from the Events page | Feasibility: the current season is a fixed value read throughout the code, and making it a test setting touches many places |
| Health checks at every refresh: no finished live-season event Ongoing or Upcoming; a team that played has a record; every playoff team has an alliance; EPA after qualifications is right; a California team or listed event has its place in the location tables | A failed health check with counts and examples | Ten events "Ongoing", 0-0-0 offseason records, alliance numbers never saved, the early EPA figure | False alarms around an event's last day |
| Email alert (choice 17) | An email naming the check and its first examples | Everything above, in production | Noise: an alert that fires every event day will be ignored |

### Risks

- Not known: whether the email alert stays in Google Cloud Monitoring's free tier.

## Choices

### Choice 1: Who app authors can contact (item 2)

**Decided Thu 12-10: GitHub issues, switched on for the repository and named as the
preferred way to reach the maintainers.** The rest of this section is the record of what
was decided between.

**What it is.** The API page's last section, "Questions and problems".

**Today.** Nothing on the site gives a contact. Issues were switched off on
chondl/statbotics until Thu 12-10. Over two years six people asked the original site about keys and limits
and about ten asked for API conveniences.

**Options.**

- **Switch on GitHub issues for chondl/statbotics and link them** (recommended). Reports
  arrive where the code is, in public, and other authors see the answers. To run: issues to
  read; spam is possible.
- **An email address.** Private. To run: an address published on the web.
- **A Chief Delphi thread.** Where the community talks. To run: a thread to watch; answers
  scattered.
- **No contact line.** The authors who most need reassurance cannot ask.

**Recommendation.** GitHub issues: public answers serve every author at once.

**Not known.** How many messages to expect.

### Choice 2: How firm the staying statement is (item 2)

**Decided Thu 12-10: the page says "6238 intends to keep the site and this API running at
these addresses in future seasons", with no date.** The rest of this section is the record of what was decided
between.

**What it is.** The API page's paragraph "The mirror is staying".

**Today.** Nothing on the site says whether the mirror will last. The original site is
offline. Two scouting-app authors said on Chief Delphi that not knowing Statbotics' future
is why they may leave it.

**Options.**

- **As written** (recommended): FRC Team 6238 "intends to keep the site and this API running
  at these addresses in future seasons", and the API page will say so first, in its dated
  "What changes" list, if an address or field has to change. Under choice 13's recommended
  option no existing value changes this round.
- **A date**, such as "through at least the 2028 season". Stronger for app authors; a
  public commitment.
- **No statement.** App authors see nothing about the future.

**Recommendation.** As written: it answers the stated worry without a date you may not want
to keep.

**Not known.** Whether a date would keep the two authors.

### Choice 3: Help button with a word or icon alone (item 3)

**Decided Thu 12-10: the icon alone.** The pictures show it. The rest of this section is
the record of what was decided between; its recommendation was not taken.

**What it is.** The control that opens a help panel. You suggested an icon.

**Today.** No help exists. The icons already in a table's title bar (search, colors,
download) are 40 pixels wide with no word.

**Options.**

- **Icon and "Help"** (recommended). About 73 pixels wide; still fits the title bar on one
  line at phone width. A first-time reader knows what it is without hovering, which a phone
  cannot do.
- **Icon alone.** 40 pixels, like the icons beside it. Quieter, but it looks like them.

**Recommendation.** Icon and "Help": the readers asking "what does this mean" are the least
likely to try an unlabeled icon.

**Not known.** How readers behave with either; neither was tried with users.

### Choice 4: Five confusing things on the site (item 3)

**Decided Thu 12-10: fix the first four on the site; do not modify the original author's
blog post, and add a box at its top describing what has changed.** The four fixes: the
Breakdown columns are colored like every other; the key gains a line for RP columns;
Ranking Score shows the official figure; the Simulation tab's EPA column shows the EPA the
run used. The fifth: the blog's EPA post keeps the original author's words untouched. A
box at the top of the post, marked as added by the mirror with its date, describes the
update rule as it is now and how ranking points are predicted now. The help text is
revised to match: the sentences that explained the four faults go, and its links may
point at the new box. The box's text is written during the build and comes to you for
approval with the remaining help text. Two of the fixes change what the site shows as
figures (Ranking Score, and the Simulation tab's EPA column); both go into the API page's
dated list of changes if they change an API value. The rest of this section is the record of what was decided
between.

**What it is.** While checking the help text, five things on the site proved wrong or
confusing in themselves. The help text explains each as it is today. A sixth, two labels for
Normalized EPA, is settled: the site uses "Normalized EPA" everywhere.

| What a user sees today | What the help text says | If fixed |
|---|---|---|
| On a 2026 Breakdown tab, Total Fuel, Teleop Fuel and Total Tower are blue for every team, even at -1.6 | "Ignore their color" | Those columns are colored like every other; the sentence goes |
| The key under tables says "Key (Percentile)", but RP columns use fixed cutoffs | Explains the two rules | A second key line for RP columns |
| Ranking Score can be higher than the official one after a disqualification (MadTown Robotics at the 2026 Northern championship: 4.73 on the site, 4.33 official) | Says it can differ | The site shows the official figure |
| The Simulation tab's EPA column is not the EPA the simulation used | Explains it with an example | The column shows the EPA the run used |
| The blog's EPA post describes an older update rule and an older way of predicting ranking points | Links only to the parts still true | The post is rewritten |

**Options.**

- **Fix the Breakdown colors and the key line; the help text explains the other three**
  (recommended). The two fixes change only how cells are colored and add one key line; the
  help text loses two sentences.
- **Fix all five.** The help text is shorter still; the Ranking Score fix changes a computed
  figure, the Simulation fix changes what a column shows, and the blog post is rewritten.
- **Fix none.** The help text ships as written.

**Recommendation.** The first: the two fixes remove visible wrongness without changing any
computed figure.

**Not known.** Whether readers still stumble on the three once explained.

### Choice 5: How often the mirror refreshes while events are being played (item 4)

**Decided Thu 12-10: every five minutes while events are being played, for this round.**
Before the 2027 season starts you intend to rework the refresh so
that it is faster and runs continuously on a dedicated server during the season.
That rework is its own piece of work and is not in this round. The home page needs
nothing changed when it arrives: it reads the live file however often the mirror writes
it. The rest of this section is the record of what was decided
between.

**What it is.** The home page never asks the mirror's server for a refresh (your
decision, Thu 12-10): it reads two static files, and the mirror rewrites the live file on
its own schedule. This choice is that schedule. It sets how old a score on the home page
can be, and what the mirror's server does all weekend.

**Today.** The mirror refreshes once an hour. An event page also asks for a refresh when
it loads, and the mirror's server allows one refresh every five minutes for the whole
site. A refresh that finds a change recomputes the season's EPA and rewrites the prepared
files, which took 85 to 89 seconds on Tue 12-08; while it runs, anything that needs the
mirror's server (not the
prepared files) waits 30 to 75 seconds. TBA itself posts a result a median of 204 seconds
after the match (measured at the 2026 Northern California championship).

**Options.** Each applies only while some event of a live season is being played; outside
those hours the hourly refresh stays.

- **Every five minutes** (recommended). A score reaches the home page within about five
  minutes of TBA having it, plus the 85 to 89 seconds of the refresh. The mirror's server
  is busy
  refreshing about a third of the time on a busy Saturday. A home page left open downloads
  about 0.1 MB an hour. This is the pace an open event page already produces today.
- **Every fifteen minutes.** The mirror's server is busy about a tenth of the time; scores can be
  a quarter of an hour old, which is slow for a reader in the stands.
- **Hourly, as today.** Nothing new to run. Home page scores are up to an hour old unless
  somebody opens an event page.
- **Back to back, each refresh starting when the last one ends.** Scores are at most about
  two minutes behind TBA. The mirror's server is refreshing all the time while events
  are played, so everything that needs it (the API, the filtered Noteworthy tab and the
  filtered Upcoming Matches tab) is slow all weekend until the refresh has a server of
  its own. You have said you
  expect to pay for that server; it is outside this round ("Problems found on the way",
  number 8).

**Recommendation.** Every five minutes: it matches what open event pages already cause,
without depending on anyone having a page open.

**Not known.** What a weekend of five-minute refreshes costs to run; it has not been
measured. Whether TBA is content with a refresh every five minutes all weekend from one
client (the checks are conditional requests, which TBA answers cheaply when nothing
changed).

### Choice 6: How pages get their team icons (item 5)

**Decided Thu 12-10: one set of icon files per season, used by every page.** No file per
team, no file per event, no icon sheets.

**What it is.** FIRST avatars are 40 by 40 pixel pictures, which TBA hands over as text.
The Teams page lists up to 3,666 teams (2026) in any order; an event page shows about 60;
a team page shows one.

**What was decided.**

- Each icon is saved again with its exact pixels and nothing attached (lossless WebP):
  about 1.1 KB a team, about 3 MB for a season of about 2,750 avatars.
- A season's icons are split into about ten icon files by team number, about 300 KB each.
  Each file maps team number to icon, written as text, so a page or the bubble chart uses
  an icon directly.
- The mirror rewrites an icon file only when an avatar in it changed, at its daily avatar
  fetch. A browser keeps each file for a day, then downloads it again only if it changed.
  A closed season's files never change.
- Every page reads the same files, after its own data.

**What was set aside.** One image per list with an index of positions (smallest, about
2 MB a season, but the mirror must join images and the bubble chart must cut icons out of
them); TBA's pictures passed through untouched (about 6.3 MB a season); a slightly lossy
save (about 2.1 MB a season); a file per event (45 to 65 KB) and a file per team (about
1 KB), which would spare a first visit the whole season's icons at the price of more kinds
of file.

**Not known.** How often avatars change during a season; believed rare outside its first
weeks. Whether 3 MB in the background is felt on a phone's first visit.

### Choice 7: NorCal and SoCal before 2026 (item 7)

**Decided Thu 12-10: nothing before 2026, with the one-line explanation.** This line is the
one explanatory sentence the round adds to a page; you chose it knowingly. The rest of this section is the record of what was decided
between.

**What it is.** What NorCal and SoCal do on the Teams, Events and Matches pages for 2025 and
earlier, when California held regionals.

**Today.** California in the District filter finds no team before 2026 and shows an empty
table with no explanation.

**Options.**

- **Nothing before 2026, with the one-line explanation** (recommended). The halves mean what
  FIRST means: who goes to which championship.
- **Apply the county rule to every year**, by each team's current address. Answers "best
  NorCal team of 2019", but it is a split FIRST never used, a team that moved is placed by
  its new address, and old events must be placed too, with their own hand-written entries.

**Recommendation.** Nothing before 2026: ranks stay comparable with FIRST's own lists.

**Not known.** Whether FIRST's rule is unchanged for 2027.

### Choice 8: The FIRST link at offseason events (item 9)

**Decided Thu 12-10: show the FIRST link whenever The Blue Alliance has a FIRST code.** The rest of this section is the record of what was decided
between.

**What it is.** Whether to show the FIRST link for offseason events. FIRST answers its "Team
or Event Not Found" page, with a not-found status, for a code it does not know.

**Today.** No FIRST link exists. Of TBA's 134 offseason events of 2026, 108 have a FIRST code
and 26, Chezy Champs among them, have none. FIRST has a page for 105 of the 108; the other 3
lead to the not-found page. Every regional, district and championship event has a code.

**Options.**

- **Show it whenever TBA has a code** (recommended). 105 useful links and 3 dead ones in
  2026; events with no code get no link.
- **Never for offseason events.** No dead links; 105 fewer useful ones.

**Recommendation.** Show it whenever TBA has a code: 35 useful links for every dead one.

**Not known.** Whether the share of dead codes holds in other seasons.

### Choice 9: The Noteworthy tab (item 10)

**Deferred with item 10.**

**What it is.** The six Noteworthy boards become the first six Match records either way.

**Today.** The Matches page has an Upcoming tab (current season only) and a Noteworthy tab
with six boards, cut off on a phone; for a past season Noteworthy is its only tab.

**Options.**

- **Move** (recommended). The Noteworthy tab leaves the Matches page; old links open the
  Highest scores board with the same year and filters; for a past season the Matches header
  link opens Match records. Every record is in one place and looks the same.
- **Keep both.** Nothing existing moves, but the same boards live in two places with two
  looks, and Noteworthy stays cut off on phones.

**Recommendation.** Move: one name and one place for each board.

**Not known.** How many outside links point at the Noteworthy tab.

### Choice 10: All time on three record boards (item 10)

**Deferred with item 10.**

**What it is.** An All time choice on Best records, Win streaks and Most matches played,
ranking whole team histories since 2002. People praised such boards on BrennanB's site
(Brennanbibic).

**Today.** No board covers more than one season.

**Options.**

- **Include All time** (recommended). A visitor who opens it downloads about 150 KB. To run:
  one more prepared file, recomputed when the season's results change.
- **Leave it out.** Every board is season by season.

**Recommendation.** Include it: these are the boards people asked for, and the data is held.

**Not known.** The file's size is estimated, not measured.

### Choice 11: Phone match row everywhere or on the Playoff Matches tab only (item 12)

**Decided Thu 12-10: the phone match row is used on every match table.** The rest of this section is the record of what
was decided between.

**What it is.** The phone match row of item 12, which fixes the cut-off blue alliance and
scores.

**Today.** One table drawing serves every match table: the event's Qual Matches and Playoff
Matches tabs, every event on a team page, and the Matches page. On a phone all of them show
the red alliance and cut off the rest.

**Options.**

- **Every match table** (recommended). One look everywhere; qualification rows keep their
  ranking-point dots. All pictures show this.
- **Playoff Matches tab only.** Qualification tables, team pages and the Matches page stay
  cut off on a phone, and the site has two looks for one kind of table. The home page uses
  the phone match row either way.

**Recommendation.** Every match table: it fixes the most-visited broken table, the team page.

**Not known.** How it feels under a thumb on a real phone.

### Choice 12: A mark beside the win prediction color (item 12)

**Decided Thu 12-10: add the check or cross mark beside the win prediction color,
everywhere.** The rest of this section is the record of what was decided between.

**What it is.** Whether the win prediction cell carries a check or cross mark as well as its
green or red color, for readers who cannot tell red from green.

**Today.** Every win prediction cell on the site uses color alone. Three people on Match
13's threads said red-green scales are unreadable to color-blind users. The home page's
event rows, as drawn, show a check or cross beside the latest result; its event cards show
color alone.

**Options.**

- **A mark everywhere** (recommended): "✓" with green and "✗" with red, in every win
  prediction cell and every event row, meaning exactly what the color means under its
  perspective. On a team page in the Team perspective "✓" means the team won.
- **Color alone everywhere**: the cells stay as today and the event rows drop their marks.

**Recommendation.** A mark everywhere: one rule, readable without color.

**Not known.** Whether the mark fits the phone match row's cell without wrapping a third
line; the home page's first drawing fit "53% ✓" in it.

### Choice 13: Playoff names in the API (item 12)

**Decided Thu 12-10: the website shows the new names; the API keeps today's values.** The rest of this section is the record of what
was decided between.

**What it is.** Two values outside programs read change with item 12 unless the API keeps
them: playoff match names ("Semis 4 Match 1" becomes "Playoff Match 4") and the event status
"Elims Ongoing". A third, the alliance field for a team at an event, is empty today because
of a fault and fills in under either option, listed on the API page.

**Today.** The API sends "Semis 4 Match 1" and "Elims Ongoing". How many outside programs
read the mirror's API is not counted; two scouting-app authors said they are wary of the
site's stability.

**Options.**

- **The website shows the new names; the API keeps today's values** (recommended). A user
  sees the new names everywhere on the site. An app author's program keeps working
  unchanged; the new names and round fields arrive as added fields, listed on the API page.
  To keep: two wordings for one match, the site's and the API's, so one more naming rule to
  own, the API's match names, kept by the mirror beside the site's.
- **The API changes too, announced on the API page with a date.** Site and API say the same
  thing. An app author who parses the old names must change their program by the date; one
  who misses the notice finds it broken.

**Recommendation.** Keep the API's values: two authors are already wary of the site's
stability, and choice 2 promises notice before a field changes.

**Not known.** How many outside programs parse playoff match names.

### Choice 14: The event Insights table at 1280 pixels (item 13)

**Decided Thu 12-10: shorten the RP column headings to match the Teams page.** If that
does not free enough width, the table's own sideways scroll is what remains. The rest of
this section is the record of what was decided between.

**What it is.** With the # column and team icons, the event Insights table no longer fits a
1,280-pixel window; its last column, RPs, goes under the table's own sideways scroll. Today
it just fits.

**Today.** The event table's RP columns are headed "Energized RP EPA", "Supercharged RP EPA"
and "Traversal RP EPA"; the Teams page heads the same figures "Energized RP",
"Supercharged RP" and "Traversal RP".

**Options.**

- **Shorten the RP headings to match the Teams page** (recommended). One name for one figure
  on both pages, and narrower columns.
- **Accept the sideways scroll** at 1,280 pixels, as narrower windows have today.
- **Leave the # column off the event Insights table.** In its default order Rank already
  counts down; a reader who sorts by another column loses the position.

**Recommendation.** Shorten the headings; if that does not free enough width, the sideways
scroll is what remains.

**Not known.** Whether the shorter headings free enough width; not measured.

### Choice 15: Using FRC Colors data (item 14)

**No longer needed (Thu 12-10): item 14 is dropped, so the mirror does not use FRC Colors
data.** The rest of this section is the record of the choice as it stood.

**What it is.** FRC Colors publishes its code under an open license but states no terms for
its color data. The mirror would copy the colors daily and credit FRC Colors under the
chart.

**Today.** The bubble charts draw every team as the same light blue dot.

**Options.**

- **Go ahead with the credit line and send its author a courtesy note** (recommended). Users
  see team colors when item 14 ships. If the author objects later, the colors come out and
  the dots return to light blue.
- **Ask its author first and wait for a yes.** Until an answer, the unticked chart shows
  light blue dots as today.

**Recommendation.** Go ahead: the data is published openly, credited, and can be withdrawn
within a day.

**Not known.** The author's view.

### Choice 16: Ranks that lag at offseason events (item 15)

**Decided Thu 12-10: include ranks in item 15.** The rest of this section is the record of
what was decided between.

**What it is.** At the FIRST Israel Off Season on Tue 12-08 at 00:49, the mirror's rank order
differed from TBA's: the mirror showed 4590 second, TBA 1574.

**Today.** Item 15 makes records, Ranking Score and RPs real. Ranks come from TBA, but the
mirror's copy was behind or different.

**Options.**

- **Include ranks in item 15** (recommended): find why the mirror's ranks differ from TBA's
  and make them agree. A reader sees ranks that match the records beside them.
- **Leave ranks as they are.** A corrected record can sit beside a rank it contradicts, such
  as 8-1-0 at rank 4, below 6-1-0 at rank 3.

**Recommendation.** Include ranks: a real record beside a wrong rank reads as a fault.

**Not known.** Whether the difference is a refresh delay or a different computation, and so
whether it shares item 15's cause.

### Choice 17: Email alert (item 17)

**What it is.** The one way item 17 reaches you: an alert rule that emails you.

**Today.** The project has no alert and no notification channel; problems are seen only by
someone who looks.

**Options.**

- **Add the email alert** (recommended): any failed health check, at most one email a
  day. The second alert of the earlier design, slow server requests, is dropped: after
  item 16 no page waits on the mirror's server.
- **No alerts.** Health checks show on the status page for whoever looks.

**Recommendation.** Add it: every fault in item 17 went unseen because nothing told
anyone.

**Not known.** Whether it stays in Google Cloud Monitoring's free tier.

## Problems found on the way

Silent problems found during the design that the round does not fix. Those it fixes are
described in their items.

1. **Ten finished 2026 offseason events still read "Ongoing"** in the API, with a live icon
   on their pages. It corrects itself at the window close and will recur for 2027 offseason
   events; the round's pages use dates, and item 17's health checks report it. Recommended:
   not in this round.
2. **Two 2026 events read "Upcoming" nine months after their dates.** Believed to clear at
   the window close; item 17 reports it. Recommended: not in this round.
3. **A previous season's event being played is missing from the Events and Matches pages**
   after the rollover (the FIRST Israel Off Season in December). If fixed, the 2027 Events
   page would list it under Ongoing and the Matches page among Upcoming matches; nothing new
   to run. Today readers find it by choosing 2026 or with search. Recommended: not in this
   round.
4. **The simulation before an event uses end-of-event ranking-point strengths**, so it
   partly knows the future; the help text avoids the claim. Recommended: not in this round.
5. **The Teams and event pages are 6 to 7 pixels wider than a phone**, because of the tab
   row, so they wobble sideways. The new tab row on a phone (item 3) is built so the page
   is exactly the phone's width, which fixes it.
6. **Every open page re-reads the 128 KB site index each minute.** Fixed in this round:
   item 16 splits the site index by how often its parts change.
7. **A TBA key ships inside the site's code, and the browser calls TBA for team photos.**
   Item 1 removes the alliances call; photos remain. Recommended: not in this round.
8. **The mirror's server and the refresh share one process**, so the filtered Noteworthy
   tab, the filtered Upcoming Matches tab and every API client stall for 30 to 75 seconds
   while a refresh runs. Item 16 takes every other page off the mirror's server. You
   intend to rework the refresh before the 2027 season
   so that it runs continuously on a dedicated server; that work is outside this round and
   gets its own design document.

## Adversarial review (folded in)

Reviews: [reader](2026-12-07-community-round-1/reviews/review-reader.md),
[reader, second](2026-12-07-community-round-1/reviews/review-reader-2.md),
[code](2026-12-07-community-round-1/reviews/review-code.md),
[outside systems](2026-12-07-community-round-1/reviews/review-outside.md).

| Material finding | Resolution |
|---|---|
| Pictures did not show the proposal as shipped; captions missing | Finished-page pictures; every caption visible and says what differs |
| "Phone match row" named three drawings | One definition in item 12 |
| Choices lacked parts | Every choice complete |
| `/api` cannot be a page | `/docs/api` |
| Item 16 larger than stated | True scope and cause in item 16 |
| Reprocessing every past season unplanned | In "What this round adds to run", with the one recorded run length |
| Win Event formula wrong for 2023 | Computed by the mirror with its own predictions |
| New prepared files outside the site's rules | Implementation overview, "Prepared files" |
| Home page file stale when TBA is quiet | The page decides which events are listed from dates |
| Updated line could not tell quiet from not checked | Three states, from two stamps in the live file |
| Home page did not say whether it keeps the refresh going | It does not: the mirror refreshes on a schedule (choice 5) |
| Test plan assumed a missing harness | Overview, "Tests" |
| Rules written twice | One owner each, overview |
| Division-alliance championships not designed | Items 1 and 12 |
| 4-alliance bracket wrong | Corrected from two played events |
| Alliances depended on the browser calling TBA | From the mirror's data |
| Live Webcast lost for previous-season events | Follows dates in any season |
| No stand-ins or recorded evidence | Overview, "Assumptions about outside systems" |
| Avatar fetch size unstated | One request per event, beside the nightly sweep |
| Operator steps not put to you | "What this round adds to run" |
| Filtered Records boards' wait misstated | Item 10 states which views ask the mirror's server and the wait |
| API values changed despite the promise of notice | Choice 13 |
| Quick-links picture contradicted choice 8 | Caption corrected |

The reviews confirmed EPA Change and the one-third playoff weight, the alliance-number
fault, the early "EPA before playoffs", offseason 0-0-0 records, the stuck "Ongoing" events
and the site's match predictions for 2024 to 2026 against the code and live data.

## New entities and identifiers

| Name or form | What it is | Durable? | On rename or removal |
|---|---|---|---|
| `/docs/api`; `/apikey` → `/docs/api` | The API page and its redirect | Yes | Old links break |
| `#playoff-matches`, `#elim-matches` kept | Event tab address | Yes | Old links open the first tab |
| Location tables in the code, one per season: California team and event halves; event coordinates. The script that makes them and the weekly GitHub workflow that checks them | Code and a scheduled job | Yes, remade each season | NorCal, SoCal and "nearest" stop working for that season |
| `district=norcal`, `district=socal` | Filter values in site and API addresses | Yes | Shared links and API clients break |
| Blog heading anchors | Help link targets | While linked | Links land at the top of the post |
| API: added fields for new match names, round and half, California half; alliance field filled | API values | Yes | App authors' programs break |
| CSV download: `#` first, rows in sort order | Changed file | Yes | Spreadsheets shift |
| Home page listing file and live file; icon files (about ten per season); Noteworthy files for every past season; the parts of the site index | Prepared files | No | Pages show the status line or placeholders |
| Event time zone, playoff format, FIRST code, dated webcasts, city; alliance lists, chips, rounds, Win Event; California half of teams and events; event coordinates | Stored fields | Yes | Their items lose their data |
| Followed events; followed teams; which home page rows are open; Show team icons | Remembered in the browser | Per device | Readers lose their choices |

## Differences from the site as built

Labels that change:

- "Elim Matches" → "Playoff Matches"; "Elims Only" → "Playoffs Only"; "Elims Ongoing" →
  "Playoffs Ongoing" on the site; "Quals vs Elims" in the blog → playoff wording.
- Playoff match names on the site ("Semis 4-1" → "Playoff Match 4").
- Alliances tab "Rank" → "Alliance" ("Division" at division events).
- On a phone, tabs are as wide as their words, not a fixed 128 pixels, and the tab row
  fades at an edge where tabs are cut off.
- Events page "Show More" → "Show all N" and "Show first 50".
- "Norm EPA" → "Normalized EPA" everywhere.
- The phone menu gains "API".

How pages get their data (item 16):

- No page falls back to the mirror's server; a missing file shows a status line.
- The site is plain files hosted by Cloudflare; the site's server is retired.
- The prepared files are kept in Cloudflare's storage; the rebuild writes them there.
- No Cloudflare Worker fronts the site or the prepared files.
- The event page no longer signals the mirror's server.
- The site index no longer lists one entry per team.
- The repository's instructions state the rule that pages read only static files.

## What is not known

Only what bears on a decision; the rest is in the implementation overview.

- What a weekend of five-minute refreshes costs to run (choice 5).
- What Cloudflare's storage costs the mirror in a month, and whether a read answered from
  its cache is billed (item 16).
- How long FIRST's team and event search data stays in its present form; the location
  tables' script depends on it (items 4 and 7).
- How the phone layouts feel on a real phone (choices 11 and 12).
- How long each past-season reprocess pauses the refresh: one run measured on
  Tue 2026-07-21; the length for each season, and for 2017 to 2024, is not measured.
- Whether TBA marks a finished alliance list complete (item 1).
- How TBA posts alliances during selection at an official event. One offseason event was
  recorded; the first official events of 2027 are recorded to find out (item 1).
- How many apps written before June 2026 are still in use, and whether any reads the
  spread or the confidence range and not only the mean (item 2).
- Why the mirror's offseason ranks differ from TBA's (choice 16), and whether Ranking Score
  and RPs share the record's cause (item 15, believed).
- Whether FIRST's California rule is unchanged for 2027 (choice 7).
- How many outside programs parse the API's playoff names (choice 13).

## Supporting documents

This document is the front door: it owns what users see, the decisions, the Terms, the
operating cost and the figures of the prepared files. Read it first; each document below
names what to read before it.

| Document | What it explains | Read before it |
|---|---|---|
| [Implementation overview](2026-12-07-community-round-1/implementation-overview.md) | For the builder: each item's notes, owners of shared rules, prepared files, rollout, outside systems and their stand-ins, tests, and unknowns that bear on no decision | This document |
| [Finished pages index](2026-12-07-community-round-1/notes/final.md) | Every finished-page picture, its state, and the figure corrections | This document |
| [Help text](2026-12-07-community-round-1/notes/help-content.md) | The full text of the 23 written help panels and their blog anchors | This document |
| [Silent degradation](2026-12-07-community-round-1/notes/silent-degradation.md) | The dated account of how past seasons' files went missing (Tue 12-08). Its proposals are superseded by items 16 and 17 as rewritten on Thu 12-10 | This document |
| [Playoffs, alliances, EPA Change, quick links](2026-12-07-community-round-1/notes/matches.md) | Design note for items 1, 8, 9 and 12, with every playoff format | This document |
| [Home page](2026-12-07-community-round-1/notes/home.md), [help](2026-12-07-community-round-1/notes/help.md), [records](2026-12-07-community-round-1/notes/records.md), [icons](2026-12-07-community-round-1/notes/icons.md), [API page, Events, NorCal](2026-12-07-community-round-1/notes/small.md) | The other design notes | This document |
| [Recorded TBA answers for the FIRST Israel Off Season](2026-12-07-community-round-1/evidence/tba-2026isios/) | Matches, alliances and rankings recorded Tue 12-08 from 00:35 to 01:23 | Nothing |
| [Community wishlist](../research/2026-12-07-community-wishlist.md) | Who asked for what, from two years of Chief Delphi threads | Nothing |
| [Match 13, scouting, phones](../research/2026-12-07-match13-scouting-phone-scores.md) | Answers to your follow-up questions, including leaderboards and phones | Nothing |
