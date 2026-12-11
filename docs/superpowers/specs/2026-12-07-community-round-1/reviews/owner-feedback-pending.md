# Owner feedback on the community round 1 spec: pending

Feedback on [the spec](../../2026-12-07-community-round-1-design.md), recorded as the owner
gives it. Nothing here is applied to the spec until the owner says to apply it.

Each entry gives the spec item it concerns, the owner's words, and what would change in the
spec. Where an entry holds my reading of the feedback and not the owner's words, it says so.

## Status

- **Pending feedback: none.** The owner's review has covered items 1 to 3; it resumes at
  item 4 (home page).
- **Applied Thu 12-10, about 17:25 PT:** F-1 to F-12 and C-1, to the spec, the help text,
  the builder's notes, the mockups and their pictures. GitHub issues were switched on for
  chondl/statbotics the same day.

## For the owner's review of items 4 to 17

F-1 and F-4 set a rule for the whole round: no explanatory sentences on the page. Applying
it changed pages the owner has not reviewed yet. This section lists what was removed, so
each cut can be confirmed or reversed when its item is reviewed. The pictures in the spec
show the pages after the cuts.

### Text removed from pages

| Item | Page | Removed |
|---|---|---|
| 4 | Home, intro band | A rewritten EPA sentence ("…rates each team by the points it adds to its alliance's score. It drives every prediction on this page."). The band now carries the live site's own sentence, word for word |
| 4 | Home, preseason, under Top 10 projected teams | "Nobody has played a 2027 match yet. These are projections carried over from each team's past seasons, on the Normalized EPA scale where 1500 is an average team. Ratings in 2027 points start after the first week 1 matches." |
| 4 | Home, preseason, champions | "They won the Einstein finals 2-1 against 868, 2910 and 2046." (the champions' names stay) |
| 4 | Home, preseason, under last season's top 5 | "Top 5 by final 2026 EPA, in 2026 points." |
| 4 | Home, no events running | "No 2027 matches have been played, so EPA is shown as Normalized EPA, where 1500 is an average team." and "Matches, predictions and rankings appear here when the event starts." |
| 4 | Home, event card footer | "Quals 41 was played but its score is not posted yet." ("Last result: Quals 44." stays) |
| 4 | Home, busy week | "Last qualification match. Then alliance selection. Playoffs start about 12:30 PM." and "Quals 14 ended at 10:27 AM." ("Break until about 11:30 AM" stays) |
| 8 | Match page, under "EPA Change" | "How far this match moved each team's EPA. Playoff matches count one third as much as qualification matches." |
| 8 | Team page, offseason event | "Offseason: this event has its own EPA. Its EPA changes do not move the season EPA." |
| 10 | Records, under the tabs | "Record holders of the 2026 season. Open a record to see its top 10 and narrow it by week, region or the offseason." |
| 10 | Records, every board card | The one-line description of what the board measures (18 of them, for example "Highest alliance score without foul points from the other alliance. Each match counted once.") |
| 10 | Records, each board page | The one or two sentences under the board's name saying what it ranks and its rules, and the sentence after "Showing 10 of 30." |
| 12 | Playoff Matches tab, before the schedule | "Round 1 is set by the bracket: Alliance 1 plays Alliance 8, 4 plays 5, 2 plays 7, 3 plays 6. Times appear when the schedule is posted; later rounds appear as the bracket fills in." ("The playoff schedule is not posted yet." stays) |

All of this explanation moves to the help panels. The help text for the home page and the
record boards is not written yet; the spec's item 3 now lists what it must take in.

### Open points raised by applying the feedback

1. **Round headings on the Playoff Matches tab (item 12).** The spec gives each round
   heading a note: "Round 1 · Upper bracket · loser moves to the lower bracket", "Round 2 ·
   Lower bracket · loser is eliminated", "Finals · best of three". Whether the note counts
   as explanatory text is the owner's call. The two sets of pictures now differ, which
   shows both: the finished-page pictures (`final-event-playoffs-*`) have the short form
   "Round 1 · Upper bracket"; the item 12 pictures (`matches-playoff-tab-*`) keep the note.
   The spec's text still describes the note.
2. **NorCal and SoCal before 2026 (item 7, choice 7).** The recommended option adds a line
   under the empty table: "California became a district in 2026. For 2025 and earlier,
   choose California in the State filter." That is an explanatory sentence on the page. It
   is left as it was, for the owner to decide with choice 7.
3. **Records on a phone (item 10).** The Records page replaces its tabs with a drop-down
   board list on a phone. F-7 chose the scrolling tab row over a drop-down for tabbed
   pages. The Records design is left as it was; the owner may want the two to match.
4. **Home page: two sets of pictures differ slightly.** The spec uses the finished-page
   pictures (`final-home-*`), which keep "Last result: Quals 44." under an event card. The
   earlier home pictures (`home-*`, one of which the spec uses for the expanded row) drop
   that line and word the break note a little differently.
5. **Spelling in the builder's notes and the review records.** The spec, the help text and
   everything a visitor reads use US spelling. The design notes, implementer notes and the
   reviews of Tue 12-08 keep the British spelling they were written in.
6. **Two icons mockups are 6 pixels wider than a phone** (`icons/event-insights.html`,
   `icons/teams-table-page5.html`), from tooltip parts copied from the live site. It does
   not show in the pictures. The build must not copy it.

## Applied feedback (the record)

### F-1. All items: less explanatory text on screen

- **Owner's words:** "Generally speaking I'm looking for less explanatory text. If I look at
  your changes versus Statbotics as it is now, your changes are putting a lot more text on
  the screen and I don't want that. I think it deviates from the essence of what Statbotics
  looks like."
- **Change (my reading):** go through every mockup and every piece of on-screen wording in
  the spec, and cut text that explains or narrates. Keep what a visitor needs in order to
  act or to read the data. The measure is the site as it is now: a changed page should not
  carry noticeably more prose than the page it replaces. This applies to notices, empty
  states, captions, subtitles and lead-in sentences.
- **Scope, settled by the owner:** the text inside the help panels stays as written. F-1
  covers only text shown on the page itself. ("Text inside help panels I don't mean to
  change but just text on the page.")

### F-2. Item 1: shorten the "Alliance selection is next" notice

- **Owner's words:** "you don't need to say 'the last was Quals 120' and also drop 'with each
  alliances...'. This is just words for the sake of having words."
- **Change:** in the notice shown on the Alliances tab before alliances are posted, remove
  "the last was Quals 120" and remove "with each alliance's EPA and its predicted chance to
  win the event".
- **Resulting text (my reading):** "**Alliance selection is next.** Qualification matches
  are over. The eight alliances appear here a few minutes after The Blue Alliance posts
  them. Reload the page to check." Following F-1, this could be cut further; the owner
  asked only for the two removals.
- **Also affects:** the mockup and its picture for this state, and any other state notice
  in item 1 written in the same pattern.

### F-3. Item 1: the Israeli offseason recording may not represent an official event

- **Owner's words:** "It seems possible that the Israeli offseason event had different
  behavior than a real district event. This will be something that we need to test once we
  have real events during the season that are run through the main FIRST FMS."
- **Change:** in item 1 and in "What is not known", state that the recorded behaviour of
  The Blue Alliance during alliance selection comes from one offseason event, and that an
  official event run through the FIRST field management system may behave differently
  (for example, alliances may arrive pick by pick). Mark the behaviour as believed, not
  seen, for official events.
- **Change:** add a calibration run to the round: record The Blue Alliance's alliances,
  matches and rankings answers through alliance selection at the first official events of
  the 2027 season, compare with the offseason recording, and correct the fake and item 1's
  design if they differ.
- **Effect on C-1, confirmed by the owner:** the design of item 1 holds under both
  behaviours: alliances arriving one pick at a time, and alliances arriving all at once.
  C-1's rewording says that, and does not replace one unproven claim with another. (The
  owner's words were "yes I don't want you to work however the alliances arrive, a pick at
  a time or all at once"; I read "don't" as a slip for "do", since it follows "yes".)

### F-4. Item 1: drop the "Win Event" explanation line above the alliances table

- **Owner's words:** "Drop this text. This is similar to the match page and the team pages
  and it doesn't say anything about the win predictions."
- **The text:** "Win Event: each alliance's chance to win the playoffs, from the same EPA
  predictions as every match, played through the whole bracket. EPA is each team's rating
  after qualifications."
- **Change:** remove the line from the Alliances tab. The table stands without a lead-in,
  as the match page and the team pages show win predictions without one.
- **Also affects:** the mockup and its picture for this state. The explanation can stay in
  the help panel for the tab (F-1 leaves help panel text alone).
- **Pattern, confirmed by the owner:** no explanatory sentences are added anywhere in the
  round. ("Don't add any explanatory sentences since the existing screens that were created
  by the original authors at Statbotics don't have that.") The same cut applies to like
  lines in every other item.

### F-5. Item 1: drop the Einstein notice

- **Owner's words:** "drop this text"
- **The text:** "**Einstein is played by the eight division winners.** Three divisions have
  finished. Each division's alliance appears here when its finals end. The bracket and
  predictions appear when all eight are known."
- **Change:** remove the whole notice from the Einstein (championship finals) state of the
  Alliances tab. The tab shows the division alliances known so far and nothing else.
- **Also affects:** the mockup and its picture for this state.
- **Open point (my reading):** with the notice gone, the spec still has to say what the
  tab shows before any division has finished. I will propose the plainest answer when
  applying (the table with no rows yet, or the tab hidden until the first alliance is
  known) and put it to the owner as a choice in the spec.

### F-6. Item 1: dashes for some teams' EPA in the Einstein alliances table (question)

- **Owner's words:** "Why do some teams not show EPA? For example pick 2 EPA in Archimedes
  or pick 3 EPA in Curie?"
- **Answer:** each Einstein alliance has four teams and three play in a match. The mirror
  keeps an EPA for a team at an event only if the team played a match there. Team 3006
  (Archimedes) and team 1714 (Curie) played no Einstein match, so the mirror has no
  Einstein record for them: it holds 24 team records at 2026cmptx for 32 alliance members
  (checked against the mirror's API on Thu 12-10). The table as designed shows a dash for
  those eight teams, and Total EPA sums the three that played.
- **Owner's objection:** "I don't think that makes sense because different matches might
  have different teams on the alliance."
- **Corrected answer:** the owner is right that an alliance may field a different three in
  each match, so "the fourth robot does not play" is not a rule. What the data shows for
  2026: 24 team records over eight alliances, and each alliance needs at least three, so
  every alliance fielded the same three teams in all its Einstein matches. A dash means
  "this team was never fielded at this event", not "this is the fourth robot". In a year
  when an alliance rotates, all four cells fill.
- **Second correction:** I said Total EPA sums the three that played. The site as built
  computes captain + pick 1 + the higher of pick 2 and pick 3, counting a team with no
  record as 0 (`alliances.tsx`). The two agree for 2026 and differ when all four played.
- **Change to the spec:** item 1 and the implementation note
  ([matches-implementation.md](../notes/matches-implementation.md)) both say "at Einstein
  the fourth did not play"; reword to the corrected answer, and state the Total EPA rule
  as the site computes it.
- **Owner's decision:** "That detail should be in the help panel for the screen."
- **Change:** add to the Alliances tab's help panel in
  [help-content.md](../notes/help-content.md), in the panel's own plain style: a dash in an
  EPA column means the team was not fielded in any match at this event; and Total EPA is
  the captain, pick 1, and the higher of pick 2 and pick 3. Nothing is added to the page
  itself (F-1, F-4).
- **Still open, no change requested:** whether a team never fielded at the event shows a
  dash (as designed and as the site does now, where it shows 0) or its EPA from its
  division. The owner has not asked for this.

### F-7. All tabbed pages: the tab row is too wide for a phone (question)

- **Owner's words:** "the tabs are much wider than can be shown on a phone. Does it make
  sense for us to adopt a hamburger menu or other UI idiom to switch between tabs when the
  screen is too narrow on a phone? I wouldn't really want to do it on desktop because
  hamburger menus aren't very common on desktop apps so I'm not quite sure what the best
  approach is here."
- **What the site does today:** every tab is a fixed 128 px wide, in one row that scrolls
  sideways with its scrollbar hidden (`pagesContent/shared/tabs.tsx`). A 390 px phone shows
  three tabs and gives no sign that more exist. An event page has up to eight.
- **Options:**
  1. **A scrolling tab row that shows it scrolls.** Tabs take the width of their words, so
     four or five fit; the row fades out at the edge where more tabs are cut off; the
     selected tab scrolls into view. Desktop is unchanged. Same idiom on both screen sizes.
  2. **A drop-down on phones.** Below a set width the row becomes one control naming the
     current tab; a tap lists all tabs. Every tab is one list away, but the other tabs are
     hidden until tapped and a switch takes two taps. Desktop keeps the row.
  3. **A hamburger menu.** Not recommended: the hamburger already means site navigation in
     the top bar, and a second one for page tabs would be read as the same thing.
- **My recommendation:** option 1. It is the smallest change, keeps the page looking like
  Statbotics, and is what phone users already know from other apps' tab rows.
- **Owner's decision:** option 1. "Let's go with the recommendation for now. I might do
  something different in the future if we look into making Statbotics work better on the
  phone."
- **Change when applying:** add the scrolling tab row to the spec as a settled part of the
  round, applying to every tabbed page, with one phone mockup. It is not a choice. Record
  in "Settled decisions" that a fuller phone design may replace it later.

### F-8. Item 2: the API page says nothing specific about caching or update frequency

- **Owner's words:** "This looks mostly good but don't be specific about how the data is
  fetched in terms of caching and how frequently you update it."
- **Change:** on the API page, remove the figures and mechanics in the "How long can I
  cache?" answer: "checked against TBA once an hour", "at most every five minutes during
  events", "the previous season keeps refreshing until Mon 12-28", and the four rules built
  on those figures. Remove any other statement of how or how often the mirror fetches.
- **What remains (my reading):** general conduct that does not commit the mirror to a
  schedule: use the event-wide requests, keep a copy of what you fetched, accept compressed
  answers, name your app. Whether the "How long can I cache?" question stays at all with a
  general answer ("older seasons do not change; keep what you fetched") or goes entirely is
  for the owner; I would drop the question and fold the one general sentence into "How do
  I behave?".

### F-9. Item 2: apps written before June 2026 should not need the EPA mean-and-spread change

- **Owner's words:** "Can we change [the migration text] so that apps written before June
  26 don't need to make the change about the EPA mean and spread. I have some people that
  have already made the change but on the whole it seems like that's an unnecessary
  change."
- **What I found (Thu 12-10):** the change is not the mirror's. The original author made it
  in the original code on Thu 2026-06-11 (commit 169330e, "2026 offseason updates"), and
  the original API, which still answers, returns the same shape as the mirror:
  `epa.total_points` is a number. Before that commit it was `{mean, sd}` and there was an
  `epa.conf` field holding a 95% range. The same commit removed the spread from the model:
  the mirror no longer computes `sd` or the range for teams.
- **So the request needs a change to the API, not only to the page's wording.** One field
  cannot be both a number and a `{mean, sd}` object. Options:
  1. **Leave the API as it is.** The mirror matches the original API as it answers today.
     Apps written before June 2026 make the change; apps written since, and the people who
     already changed, need nothing. The page states the difference.
  2. **A second address that answers in the old shape.** Every app must change its address
     to reach the mirror anyway, so an old app would pick the old-shape address and change
     nothing else. `mean` is the current number. `sd` and `conf` are no longer computed, so
     they would be absent or empty unless the spread calculation is restored, which is a
     change to the rating code. The mirror then keeps two shapes for as long as it runs.
  3. **Change the main address back to the old shape.** Breaks the people who already
     changed and any app written against the original API since June 2026.
- **My recommendation:** option 1, on the ground that the mirror should answer as the
  original does and should not grow a second API to keep. Option 2 is workable if the owner
  knows of old apps worth sparing; it then needs a decision on `sd` and `conf`.
- **Not known:** how many apps written before June 2026 are still in use, and whether any
  of them reads `sd` or `conf` and not only `mean`.
- **Owner's decision:** option 1. "I think leave the API as it is. I'm guessing most people
  haven't adopted the change but I think just be clear about it."
- **Change when applying:** the API stays as it is; no choice is added to the spec. On the
  API page, make the migration answer plain and prominent, since most old apps are expected
  to hit it: say that the original API changed in June 2026, that `epa.total_points` is now
  a number where it was `{mean, sd}`, that `epa.conf` is gone, and show the one-line fix
  (read `total_points` where the app read `total_points.mean`). State that the mirror
  answers exactly as the original API does today.

### F-10. Choice 1 (item 2): GitHub issues, and they are the preferred contact

- **Owner's words:** "Yes open GitHub issues and make that the preferred way to reach out."
- **Decision:** choice 1 is settled as recommended: switch on GitHub issues for
  chondl/statbotics and link them from the site.
- **Change:** move choice 1 from "Decisions needed from you" to "Settled decisions". On the
  API page, and anywhere else the round names a contact, GitHub issues is the first and
  preferred way to reach the mirror's maintainers.
- **Action outside the spec:** issues are switched off on chondl/statbotics today (checked
  Thu 12-10). Switching them on is a repository setting. I read the owner's "yes" as the
  go-ahead for it, but hold it with the rest of this feedback until told to apply; the
  link on the site ships with the round, so nothing points at issues before then.
- **Not settled by this feedback:** whether a second contact is listed after issues, and
  which. As written the spec lists none; I will leave it at issues only.

### F-11. Outside this round: the repository will move to the 6238 organization, and the branches will be restructured

- **Owner's words:** "We are going to probably want to move the mirror from
  chondl/statbotics to the 6238 organization at github, but not as part of this set of
  changes. We'll also probably want to restructure the branches so it's a much more typical
  main branch with PRs coming off of it (since the odds of us applying these changes
  upstream a piece at a time are basically zero, since we've made so many changes)."
- **Change to the spec:** none to the round's scope. Add one line to "Settled decisions"
  saying both are planned and are not part of this round.
- **Effect on this round (my reading):** the round writes the repository's address in a
  few places: the GitHub issues link (F-10), the API page's source link, and the "changes"
  list. GitHub redirects links to a moved repository, so they keep working, but the site
  should hold the repository address in one place so the move is a one-line change. The
  round should also add nothing that depends on the branch names `cph-staging` or
  `cph-master` beyond what the deploy already uses.

### F-12. Item 3 (help): icon only, no transition, US spelling

- **Owner's words:** "Let's drop the word 'help' here. Let's just have the blue icon with
  the question mark. It's a pretty well-known idiom and I don't think we need the word
  'help.' The help panel doesn't need to slide in. It can just appear and disappear. We
  don't need a transition. Use USA spelling for 'Colors'. I've skimmed the help-content.md
  file and overall the voice seems pretty solid."
- **Change 1:** the help control is the blue question-mark icon alone, with no word beside
  it, on desktop and phone. (My addition: the icon keeps "Help" as its name for screen
  readers and as its hover text, which puts no word on the screen.)
- **Change 2:** the help panel appears and disappears at once. Remove the slide-in and any
  other transition from the design and the mockups.
- **Change 3:** US spelling in everything a visitor reads: "Colors", not "Colours". Check
  the help panels in [help-content.md](../notes/help-content.md), every label in the
  mockups, and the wording quoted in the spec for other British spellings ("colour",
  "favourite", "centre", "normalise" and the like) and change them all. (My reading: this
  covers the site's text. The spec's own prose is written for the owner; I will move it to
  US spelling too unless told otherwise, so one spelling runs through the set.)
- **No change:** the voice of the help panels is approved as it stands.
- **Also affects:** every picture that shows the help control or an open panel.

## Corrections of my own (applied with the above)

### C-1. Item 1: "pick by pick" wording contradicts the recorded evidence

- **Where:** the Summary row for item 1 and the state table row in item 1.
- **What is wrong:** both say alliances fill in "pick by pick". The recording at the FIRST
  Israel Off Season (Tue 12-08) showed The Blue Alliance holding one captain for 55 minutes
  and then all eight complete alliances at once. The body paragraph of item 1 already says
  this.
- **Change:** reword both lines to say the tabs show whatever alliances The Blue Alliance
  has published, without claiming pick-by-pick updates.
