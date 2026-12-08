# Three small changes: the API page, longer event lists, NorCal and SoCal

Designer note for the owner, written Mon 2026-12-07 (Pacific). Three features, each kept
small. The details behind every number are in
[the implementer note](small-implementation.md).

Terms used throughout:

- **The mirror** is our copy of Statbotics at statbotics.popcornpenguins.com.
- **The API page** is the new page for people who build apps on the Statbotics API.
- **A group** is one of the three lists on the Events page: Ongoing, Upcoming, Completed.
- **The jump list** is a new row of links at the top of the Events page, one per group.
- **The District filter** is the existing drop-down list named "District" on the Teams,
  Events and Matches pages.
- **NorCal** and **SoCal** are the two halves of the California district that FIRST uses to
  send teams to its two California championships. Together they are **the halves**.
- **A rank card** is one of the blue boxes on a team's page that says "2, Worldwide, out of
  3729".

## 1. The API page says no key is required

### What is wrong today

The page at /apikey says "Use this key to access the Statbotics REST API", promises a limit
of 100 requests a minute, and then shows "Loading..." for ever. It asks the original site
for a key, and the original site refuses. The mirror's API needs no key and has no limit:
I sent requests with no key, with a made-up key, and 120 in a row, and every one was
answered. Nothing on the site links to /apikey, so few people meet it, but anyone who
remembers the old address finds a broken page that tells them the wrong thing.

![The /apikey page today](../images/small-api-today-desktop.png)

### What a user sees

The page moves to **/api** and becomes the page for app authors. The old address /apikey
sends the browser to /api, so old links and bookmarks keep working. The "API" item in the
top bar opens this page instead of the long reference page, and the same "API" item is
added to the phone menu, which has none today. The reference page stays at its address
and the API page links to it as "API reference".

The page is plain text in the style of the blog: no controls, nothing to load. It answers,
in order, the questions an app author has:

1. Is a key needed? No. The first sentence says so.
2. Where is the API? The base address, in a box that wraps on a phone.
3. How do I get a whole event without hundreds of requests? The two requests app authors
   most often miss: every team at an event with its EPA breakdown, and every match at an
   event with its score breakdown. Each is one request, shown with a real example from the
   2026 Southern California championship and its size. One picklist author believed he
   needed one request per team and saw loads of over 30 seconds; this section is for him.
4. How long can I cache? What is true today: the current season and, until December 27,
   the previous season are checked against The Blue Alliance once an hour, and at most
   every five minutes while someone has a live event's page open. Older seasons change
   rarely. From that the page gives four plain rules, including "fetch before you travel,
   venue internet is poor".
5. How do I behave? Five short requests: use the event-wide requests, cache, accept
   compressed answers (match data is eight times smaller), download one request at a
   time, name your app.
6. Will it stay? A short statement that FRC Team 6238 runs the mirror and intends to keep
   it running at these addresses. Two scouting-app authors have said they may leave
   Statbotics because they do not know its future; this paragraph is for them.
7. How do I move from the original API? Change the address. The page names the two field
   changes from June 2026 that break older apps, and shows the three lines that point the
   Python package at the mirror. I ran those lines; they work.

![The API page on a desktop](../images/small-api-desktop.png)

On a phone the text wraps, the base address and the requests wrap inside their boxes, and
the longer code examples scroll sideways inside their own boxes. The page itself never
scrolls sideways.

![The API page on a phone](../images/small-api-phone.png)
![The caching section on a phone](../images/small-api-caching-phone.png)

### The page's full text

> **Statbotics API**
>
> The Statbotics API is free and needs no key. Send an ordinary HTTPS GET request; every
> answer is JSON.
>
> **Base address**
> `https://api-statbotics.popcornpenguins.com/v3`
> The API reference lists every request and every field, and lets you try each request in
> the browser.
>
> **All teams at an event, in one request**
> `GET /v3/team_events?event=2026cascmp&limit=1000`
> This returns one record per team at the event: its EPA, the EPA breakdown into auto,
> teleop, endgame and the season's scoring parts, its win-loss record and its rank at the
> event. It replaces one request per team. For the 60 teams at the 2026 FIRST California
> Southern State Championship the answer is 71 KB, or 10 KB compressed.
> *(A shortened example answer for team 4414 follows.)*
>
> **All matches at an event, in one request**
> `GET /v3/matches?event=2026cascmp&limit=1000`
> This returns one record per match: the teams on each alliance, the prediction made
> before the match, the final score, and each alliance's score breakdown into auto,
> teleop, endgame, ranking points and the season's scoring parts. Use it to check your
> scouts' totals against the official ones. For the same event the answer holds 135
> matches: 776 KB, or 95 KB compressed.
> Results for single robots, such as which robot climbed, are not in it. The Blue Alliance
> has them.
> Use any event key in place of `2026cascmp`. The key is the last part of the address of
> every event page on this site. A request returns at most 1000 records; to get more,
> repeat it with `offset=1000`, then `offset=2000`, and so on.
>
> **How often the data changes**
> The current season updates all year. The previous season also updates until December
> 27, so that its offseason events fill in.
> - For those seasons the mirror asks The Blue Alliance for changes once an hour. While
>   someone has the page of an event in progress open on this site, it asks at most every
>   five minutes. When something changed, the mirror recomputes EPA and the API answers
>   with the new numbers.
> - Older seasons change rarely: when The Blue Alliance corrects an old result, or when
>   the mirror improves how it computes EPA.
>
> So it is safe to cache:
> - during an event, repeat a request no more than once every five minutes;
> - outside an event, once an hour is enough;
> - for older seasons, fetch once and keep the answer;
> - before you travel to an event, fetch both event requests above and keep them on the
>   device. Venue internet is often poor.
>
> **Please use it considerately**
> The API has no rate limit. It runs on one small server that a team pays for. Please:
> - use the event-wide requests above instead of one request per team or per match;
> - cache as described above;
> - accept compressed answers. Most HTTP libraries do this by default, and it makes match
>   data eight times smaller;
> - make large downloads one request at a time, not many at once;
> - send a `User-Agent` header that names your app.
>
> **The mirror is staying**
> The original Statbotics site, statbotics.io, is offline. FRC Team 6238, the Popcorn
> Penguins, runs this copy of Statbotics and intends to keep the site and this API
> running at these addresses in future seasons. If an address or a field has to change,
> this page will say so first.
>
> **Moving from api.statbotics.io**
> Change the base address. Requests and field names are those of version 3 of the
> original API. Apps written before June 2026 need two changes: `epa.total_points` is now
> a number instead of an object with `mean` and `sd`, and `epa.conf` no longer exists.
> With the Python package `statbotics`, set the address once after creating the client:
> *(three lines of Python follow)*
>
> **Questions and problems**
> Open an issue at github.com/chondl/statbotics. *(See "Choice for the owner" below.)*

### Every other mention of keys, and its replacement

| Where a user meets it | Today | Replacement |
|---|---|---|
| /apikey | The broken key page | Sends the browser to /api |
| "API" in the top bar (desktop) | Opens the long reference page | Opens the API page |
| The phone menu | Has no API item | "API" between "Matches" and "Blog", opening the API page |
| The API reference's heading text (seen at /docs/rest and api-statbotics.popcornpenguins.com/docs) | "The REST API for Statbotics. Please be nice to our servers! If you are looking to do large-scale data science projects, use the CSV exports on the GitHub repo." The CSV exports are the original author's and were last updated in February 2025 | "The Statbotics API, served by the Popcorn Penguins mirror of Statbotics. No key is needed and there is no rate limit. Fetch a whole event at once with /v3/team_events?event=&lt;key&gt;&limit=1000 and /v3/matches?event=&lt;key&gt;&limit=1000, and cache answers. How often the data changes: statbotics.popcornpenguins.com/api" |
| /docs/python | The Python package's manual, which says "Visit statbotics.io"; the package calls the original site unless told otherwise | One line above the manual: "This package calls statbotics.io unless told otherwise. To use this site's API, set `sb.BASE_URL = "https://api-statbotics.popcornpenguins.com/v3"` after creating the client. See the API page." |
| Blog, "Statbotics introduction", question "Where can I access EPA data?" | Links "REST" to the reference page | Same words; "REST" links to the API page |
| The API's own error messages "Missing API key", "Invalid API key", "Rate limit exceeded. Max 100 requests per minute." | Never shown today, because the key check is switched off | Removed with the unused key code |

Older blog posts that mention the "Python API" describe history and stay as they are.

## 2. The Events page shows up to 50 events per group

### What is wrong today

Each group shows 8 events and a "Show More" button. Only one group can be open at a time.
In season almost every group is longer than 8: on the Saturday of week 3 of 2026 there
were 38 events in progress, 239 still to come and 63 finished.

![The Events page today, desktop](../images/small-events-today-desktop.png)
![The Events page today, phone](../images/small-events-today-phone.png)

### How often a group is longer than 50

I counted the groups on every day of the 2026 and 2027 seasons, from the mirror's own
event lists:

- **Ongoing never passes 50.** The most events in progress on one day was 38 (Fri
  2026-03-20) and 41 (Fri 2027-03-19). So the Ongoing group always shows in full.
- **Upcoming passes 50 for most of the season** when no filter is set, because the whole
  season is listed before it starts: in 2026 on 232 of the days from Fri 02-20 to Thu
  12-31, since offseason events kept it long into the autumn; in 2027, with the events
  published so far, until about week 5.
- **Completed passes 50 from week 3 onward.**
- **With the Week filter set, no group in weeks 1 to 8 passes 50**: the largest week has
  42 events. Only "Offseason" does, with 128 events in 2026.

So 50 removes the button for anyone who picks a week, and for the Ongoing group always.
Without a filter, Upcoming and Completed still need it for most of the season. That is a
smaller problem than it sounds, because of the order change below: the 50 shown are the
50 a reader most likely wants.

### What a user sees

![The Events page proposed, desktop, on Sat 2026-03-21](../images/small-events-proposed-desktop.png)

- Each group shows up to 50 events. A group of 50 or fewer shows all of them and has no
  button.
- **The order within each group:** Ongoing as today (events playing matches first, then
  the strongest field first). Upcoming as today, soonest first. **Completed changes to
  most recent first.** Today it is oldest first, so with 50 shown in April a reader would
  see week 1 and 2 and never last weekend.
- **The jump list** sits under the filters: "Ongoing (38)", "Upcoming (239)",
  "Completed (63)". Each moves the page to that group. It appears only when two or more
  groups are on the page. The items are 40 pixels tall so a finger hits them.
- **A group with more than 50** has a button "Show all 239" beside its heading, and the
  same button again under its fiftieth event, next to the words "Showing 50 of 239
  upcoming events". The second button is where the reader's thumb is after scrolling
  through 50 events. After a click the group shows every event and both buttons read
  "Show first 50". Each group opens and closes on its own; opening one no longer closes
  another.

![The end of a long group, desktop](../images/small-events-group-end-desktop.png)

On a phone the cards stand one above another as today. A card is now only as tall as its
text: a one-line name no longer sits in a fixed box with empty space under it. That makes
a card about a quarter shorter, which matters with 50 of them.

![The Events page proposed, phone](../images/small-events-proposed-phone.png)
![The end of a long group, phone](../images/small-events-group-end-phone.png)

**How long the page gets.** On the in-season Saturday above, the page holds 138 cards.
On a desktop it is about 7,100 pixels tall, seven screens. On a phone it is about 20,400
pixels, some 24 screens; the jump list and the button under each group are there so that
no one has to scroll all of it.

**Edge cases.**

- No events at all (a new season before its events are published, or a filter that
  matches nothing): "No Events Found", as today.
- One group only (on Mon 2026-12-07 the 2027 page has 224 Upcoming events and nothing
  else): no jump list; 50 cards and the "Show all 224" button.
- Very long names are cut at 45 characters with "...", as today.
- Old seasons are all Completed: 50 most recent events, then the button.
- The Table tab is unchanged.

**Cost.** No new request and no new data: the page already loads every event of the year
in one file (10.7 KB compressed for 2027). Only drawing more cards costs anything. On the
live site, opening the 2026 Completed group of 339 events took 73 milliseconds on the
machine I used; 150 cards on a phone should be well under a second. That phone figure is
an estimate, not a measurement on a phone.

## 3. NorCal and SoCal filters

### How FIRST splits California

California became one FIRST district in the **2026** season, not 2025: The Blue Alliance
has no California district for 2025, and FIRST's own document says California moved to
districts "for the 2026 season". The district has two championships: the Northern
championship (2026cancmp, in Daly City) and the Southern championship (2026cascmp, in
Anaheim).

FIRST's rule, from its "California District Details" (revised Wed 2025-02-05): the line
is the northern border of San Luis Obispo, Kern and San Bernardino counties. Teams in those
three counties and in Santa Barbara, Ventura, Los Angeles, Orange, Riverside, San Diego
and Imperial counties are Southern California. Teams in the other 48 counties are Northern
California. A team's half comes from **the county of its registered address**, not from
where it competes. Each half ranks its own teams, and the top 60 of each half go to that
half's championship.

### Can the mirror apply the rule? Yes

The Blue Alliance gives every team a city, and most a postal code. Counting the 296 teams
in the 2026 California district:

- 231 are placed by postal code, and 62 by city where the postal code is missing or is
  not a mapped postal area.
- 3 need a hand-written entry, because their city is a neighbourhood or a nickname:
  North Hollywood and Winnetka (both Los Angeles, so SoCal), and Carmel (Monterey County,
  so NorCal).
- Where a team had both, postal code and city never disagreed.
- **Check against FIRST's own split:** of the 122 teams at the two 2026 championships,
  every one is on the side the rule gives. None is wrong.

Result for 2026: **NorCal 145 teams, SoCal 151** at The Blue Alliance; in the mirror,
which counts only teams that played, **NorCal 141, SoCal 150**. No team is left ambiguous.
New teams each year are placed by the same rule; one whose city is not a recognised place
would need a hand-written entry like the three above.

**Events** are placed by the county of the city they are held in. The 18 California
district events of 2026 split 9 and 9, each half including its championship. Ventura is
a nickname for the city of San Buenaventura and needs the same kind of hand-written entry.

### What a user sees

The District filter gets two entries directly under "California": **NorCal** and
**SoCal**. They do not go in the State filter: the halves are FIRST's district rule, not a
place, and the State filter keeps meaning the state. The short names are what FRC people
in California say, they fit the phone-width filter box, which cuts "Country" to "Cou…"
today, and Match 13 uses "NorCal" for the same thing.

![The District filter with NorCal and SoCal, Teams page, desktop](../images/small-norcal-filter-desktop.png)
![The District filter with NorCal and SoCal, Teams page, phone](../images/small-norcal-filter-phone.png)

- **Teams page:** NorCal lists the teams whose address is in NorCal, wherever they
  played. The table, sorting and colours are unchanged; "EPA Rank" stays the world rank.
- **Events page:** NorCal lists the California district events held in NorCal.
  Offseason events in California are not in any district today and stay out of both
  halves, as they stay out of "California".
- **Matches page:** NorCal shows matches at events held in NorCal. A SoCal team playing
  at a NorCal event appears there. This follows how the Matches page already filters by
  the event, not by the team.
- **The address bar** shows `?district=norcal` or `?district=socal`, so a filtered page
  can be shared.
- **A team's page** gets one more rank card for a California team: after "California" it
  shows "NorCal" or "SoCal", the team's rank among its half's teams, "out of 141" or
  "out of 150". The order is from the widest field to the narrowest: Worldwide, USA,
  California, NorCal. A click on the card opens the Teams page filtered to that half.
  Four cards already fit on a phone today, as for Mid-Atlantic teams.

![Team 254's page with its NorCal rank, desktop](../images/small-norcal-team-desktop.png)
![Team 254's page with its NorCal rank, phone](../images/small-norcal-team-phone.png)

**Years.** The halves apply from 2026 on. For 2025 and earlier there was no California
district, so NorCal, SoCal and California in the District filter find no team. Today that
shows an empty table with no explanation. The design adds one line under the empty table
for these three entries: "California became a district in 2026. For 2025 and earlier,
choose California in the State filter." A team page for 2025 or earlier shows no NorCal
or SoCal card.

**Edge cases.** A team that moves across the line between seasons changes half with its
address, from the next season on. A team with no address in The Blue Alliance's data and
no hand-written entry gets no half: it appears under California but under neither NorCal
nor SoCal, and its page shows no half card. In 2026 there is no such team.

## Choice for the owner: who app authors can contact

**What it is.** The last section of the API page tells app authors where to send questions
and problem reports. The mockup says "Open an issue at github.com/chondl/statbotics".

**Today.** Issues are switched off on that repository, so the line would lead nowhere
until they are switched on. Nothing on the site gives a contact today.

**Options.**

- **Switch on issues for chondl/statbotics and link them** (recommended). Reports arrive
  where the code is, in public, and other authors see the answers. Cost: issues to read;
  spam is possible.
- **An e-mail address.** Private and simple. Cost: an address published on the web.
- **A Chief Delphi thread.** Where the community already talks about Statbotics. Cost:
  the owner has to watch a thread; answers are scattered.
- **No contact line.** Cost: the authors who most need reassurance have no way to ask.

**Not known:** how many messages to expect. Six people asked the original site for keys
and limits, and about ten asked for API conveniences, over two years.

## Choice for the owner: how firm the "staying" statement is

**What it is.** The API page's paragraph "The mirror is staying". The mockup says the team
"intends to keep the site and this API running at these addresses in future seasons" and
promises notice on this page before an address or field changes.

**Options.**

- **As written** (recommended): a clear intention without a date. It answers the worry
  app authors stated without a promise the owner may not want to make.
- **A date**, for example "through at least the 2028 season". Stronger for app authors.
  Cost: a public commitment.
- **No statement.** Cost: two authors have said the unknown future is why they may leave.

## Choice for the owner: NorCal and SoCal before 2026

**What it is.** What NorCal and SoCal do on the Teams, Events and Matches pages for 2025
and earlier, when California held regionals.

**Options.**

- **Nothing before 2026, with the one-line explanation** (recommended). The halves mean
  what FIRST means by them: who goes to which championship. Ranks stay comparable with
  FIRST's own lists.
- **Apply the county rule to every year,** placing each team by its current address.
  Useful for "best NorCal team of 2019". Cost: for old seasons it is a map split FIRST
  never used, a team that moved would be placed by its new address, and old events would
  need placing too.
