# Review of the display fixes design

Reviewed: [2026-12-11-display-fixes-design.md](../../2026-12-11-display-fixes-design.md)
and the 13 pictures in `../images/`, read as the owner (product manager, UX lead and
engineering manager) who will approve or redirect from the page alone. The four lenses of
the reviewing-a-document skill were applied, then the house rules named in the request.
Every picture was opened and compared with the text beside it. Two claims were checked
against the code where the page alone could not settle them (finding 2 and the bare star
on the home page).

16 findings, most serious first. Line numbers are lines of the design document.

## Findings

1. **The Noteworthy "after" picture still has the check marks (Lens 1, pictures).**
   - design.md:200 — "![The Noteworthy tab with fixes 9 and 12](…/noteworthy-after.png)" —
     the picture shows "99% ✓", "100% ✓" in every Win Pred cell, so fix 9 is not drawn in
     it; only the alliance chips are gone. It also shows none of fixes 15 and 17, which
     the table at lines 40 and 42 gives to all match tables. An owner comparing the picture
     with the text sees a design that contradicts fix 9 (line 157: "This holds in every
     match table") — Redraw the picture with fixes 9, 15 and 17 applied and caption it with
     all the fixes it shows, or, if only fix 12 is meant to be shown, caption it "with fix
     12 only; fixes 9, 15 and 17 are not drawn".

2. **Fix 9 describes the mark as "correct prediction", which is not what it means on the
   team match list (Lens 1, Lens 3).**
   - design.md:156 — "A correct prediction shows the percent on green with no mark. A wrong
     one keeps the ✗ on red. This holds in every match table" — on a team's page the
     Perspective choice (visible in team-empty-before.png: "Team (Green = Team Won Match)"
     or "Predicted Winner (Green = Correct Prediction)") decides what green means, and under
     the default "Team" setting green and the mark follow whether the team won, not whether
     the prediction was right (`frontend/src/components/matchRow.ts` lines 78 to 90: a row
     reading "Lose 30%" that the team won is green with a check). The fix as written is
     wrong for the very table the "after" picture shows, and the Risks entry at line 370
     ("right and wrong differ by color and by the presence of ✗") repeats it — State the
     rule in terms that hold under both Perspective settings: "a green cell has no mark, a
     red cell keeps ✗", and say in one sentence what green means under each setting.

3. **The by-eye check is a manual step of shipping, and four fixes have no test (Lens 1,
   house rule on automated shipping).**
   - design.md:359 — "Spacing and alignment are checked by eye on the preview address
     before the site's address moves, against the pictures here" — this puts a manual check
     inside the ship, which the owner's rule forbids ("No step of shipping checks … by
     hand"), and it contradicts line 345, "Each fix is tested once, at the lowest level
     that can show it", for fixes 1, 15, 17 and 18. Line 346, "none needs a browser", also
     sits against line 332, where "and N more" is decided "in the browser by measuring":
     the measuring itself has no test. "Preview address" is not defined on the page —
     Either give each of the four a markup test (the highlight's padding class, the absent
     rule, the fixed slot's presence and width, the spacing classes) and drop the by-eye
     row, or put this in [Choices](#) as a choice for the owner: what an automated check of
     spacing would cost against accepting no check. Say what covers the browser-side
     measuring in fix 2.

4. **The opening count does not match the Status column (Lens 1).**
   - design.md:5 — "Sixteen are settled by what you said; two carry a choice for you …
     and one changes a help panel's wording" — the table marks 17 fixes "Settled" (fix 8 is
     "Settled; Choice 2 asks about other pages", fix 18 "Settled, see the picture") and one
     as a choice (fix 7). Fix 14, the one whose help wording needs approval, is marked plain
     "Settled" at line 39 with no pointer to "Help text to approve" — Make the two agree:
     say "Seventeen are settled; fix 7 carries Choice 1; Choice 2 asks whether fix 8 extends
     to five other tabs; fix 14 brings one help wording to approve", and put the link to
     [Help text to approve] in fix 14's Status cell.

5. **Choice 2 cannot be decided from the page: nothing shows what a visitor sees (house
   rule on choices, Lens 3).**
   - design.md:291 — "Option 1: fix all six. Each of the five loses its heading like
     Overview, and its help button moves to the right end of the first row of the tab's
     contents." — there is no picture of any of the five tabs, today or after, and line 299
     ("where a tab has no natural first row the button takes a short row of its own") does
     not say which tabs those are. Line 302, "Not known. Nothing", is then too strong: where
     the help button lands on each of the five is not yet shown — Add a today picture and
     an option 1 picture for at least one filter-row tab (Upcoming) and one Compare tab,
     add a column to the table at line 280 saying where the help button goes on each, and
     list under "Not known" any tab whose placement is undecided.

6. **No picture shows a wrong prediction, the one case that keeps a mark (Lens 3).**
   - design.md:157 — "A wrong one keeps the ✗ on red." — every Win Pred cell in
     team-list-before/after and noteworthy-before/after is green, so the owner never sees
     the state the fix leaves a mark on, nor how a red cell with ✗ sits beside green cells
     without one — Use a table with at least one wrong prediction for the fix 9 picture, or
     add a small crop of a red cell beside a green one.

7. **Claims about the phone have no picture and no stated width (Lens 3).**
   - design.md:63 — "which fits in two lines on a computer and on a phone" — also line 90
     ("the distance between stacked blocks goes from 14 px to 24 px"), line 191 (phone match
     rows) and line 260 ("Star can wrap onto its own line above the name"). All 13 pictures
     are computer width. The wrap in option B is a visible cost the owner is asked to weigh
     without seeing it — Add one phone picture of the home page after and one of each Follow
     option on a phone, or state the phone width the claims were measured at and say that no
     phone picture was made.

8. **"Panel" names two things (Lens 1, one name per thing).**
   - design.md:75 — "The panels keep their borders, order and contents." — here and in
     lines 30 and 80 to 90 a panel is a bordered box on the home page; in line 132 ("opens
     the same panel"), line 306 ("One panel names the column", "the team page's 'Season
     Overview' panel") and line 319 ("No panel mentions") it is the help pop-up — Keep
     "panel" for the home page boxes and call the other "help panel" everywhere, defined
     once in "Terms used below" (the opening line already says "a help panel's wording").

9. **Several things have more than one name (Lens 1, one name per thing).**
   - design.md:381 — "The types line of a week" — the same line is "each week's event
     types" (line 58), "The row's first line" (line 69) and "the week line" (line 351); the
     line under it is "the country line" (line 70) — Pick "types line" and "country line",
     define both with the terms, and use them at all four places.
   - design.md:367 — "The mockup shows it fitting at 974 px" — elsewhere the same thing is
     an "after" picture (line 9) — Write "The after picture shows it fitting at 974 px".
   - design.md:319 — "the page size" — also line 336; elsewhere it is "50 rows at first"
     (lines 31, 110, 118) and the "Rows / Page" menu (line 111). Likewise "team table"
     (line 31), "table of teams" (line 110) and "the shared table" (line 336) — Use "rows
     per page" and "team table" throughout.

10. **The Events line no longer adds up to the events box, and the page does not say so
    (Lens 1, Lens 3).**
    - design.md:65 — "'At a glance' reads '61 regionals, 129 district events, 25 district
      championships'" — that sums to 215 while the box above it in home-after.png still
      says "224 events" and Week 8's count "stays 9" (line 70). An owner reading the picture
      sees two totals that differ by 9 with no sentence explaining it — Add one sentence:
      the 224 keeps counting the 8 championship divisions and Einstein, which the
      Championship line stands for; or say that the box changes too.

11. **The in-season home page and the "nothing listed this week" card change unseen
    (Lens 2, Lens 3).**
    - design.md:88 — "The same values apply to the in-season home page, whose panels are
      built from the same parts: the events panel and the panels beside it" — "the events
      panel", "the panels beside it" and line 99's "'nothing listed this week' card" are
      named without a definition or a picture, and the Risks entry at line 374 says the page
      cannot be seen with real data until Sun 2027-02-28. The owner is approving spacing on
      a page the document does not show — Add a picture of the in-season home page drawn
      from the recorded in-season fixtures with the new spacing, or say plainly that no
      picture exists and what will stand in for the owner's look at it.

12. **The table's Page column and the section headings disagree (Lens 1).**
    - design.md:39 — "| 14 | Team | The EPA change column's header is "ΔEPA" | Settled |" —
      fixes 14 and 16 are filed under page "Team" in the table but described under "Match
      tables (fixes 9 and 12 to 17)" (line 146), and line 5 says the fixes are "grouped by
      the page they change". The rows are also out of number order in three places (18
      after 5, 9 after 11, 14 between 13 and 15 under another page). Fix 7 is listed in the
      heading "Team page (fixes 7, 8, 10, 11)" but that section has no paragraph for it —
      Give 14 and 16 the same group in the table as in the headings ("Match tables, team
      match list only"), and add under the Team page section one line: "Fix 7 is Choice 1".

13. **Two body sections tell how the code used to work (house rule on design documents).**
    - design.md:94 — "### Why two raw labels showed" and design.md:102 — "### Why 4065 had
      no name" — "The page was written to expect…", "The listing file gave…", "The page
      found names in…" are history in the flow of the design; the design statements inside
      them ("the page uses the file's names", "the file will carry each champion's name")
      are what the reader needs — Keep those two design sentences under fixes 3 to 5 and
      move the causes to "What changes where", which already serves as the list of
      differences from the code as built.

14. **The ranking point dots look smaller in the "after" picture and the text does not say
    so (Lens 1, pictures).**
    - design.md:183 — "the ranking point dots sit in a slot of fixed width to its right" —
      in team-list-after.png the dots are visibly smaller than in team-list-before.png
      (compare "487••" in the first row). Fix 17 names no change of dot size — Say that the
      dots shrink and by how much, or redraw the picture with dots at today's size.

15. **"The two exceptions are untouched" reads wrongly beside fixes 9 and 12 (Lens 2).**
    - design.md:338 — "The tenet holds. No page gains a request … The two exceptions are
      untouched." — "the tenet" and "the two exceptions" are not defined on this page, and
      the two exceptions are the filtered Noteworthy and Upcoming tabs, whose rows fixes 9,
      12 and 17 do change — Write "Pages still read only static files: no new file, no call
      to the mirror's server, no Worker. The filtered Noteworthy and Upcoming tabs call the
      mirror's server exactly as before; only how their rows are drawn changes."

16. **Fix 8 is pictured only where the tab row is also gone (Lens 3).**
    - design.md:130 — "The heading "Overview" under the tab row is removed, with the rule
      below it. The help button moves to the right end of the first row of the tab's
      contents" — team-empty-after.png shows a team with no matches, where fix 10 removes
      the tab row too. The usual case, a team that has played, keeps the tab row and has the
      record line as its first row, so "the 'EPA Breakdown' row" may not be the first row
      there; no picture shows it — Add an "after" picture of a team with completed matches,
      and name the row the help button sits on in that case.

## Lens by lens

- **Lens 1 (the set agrees with itself):** findings 1, 2, 3, 4, 8, 9, 10, 12, 14.
- **Lens 2 (nothing assumed):** findings 11, 15, and "preview address" in finding 3.
  "Match table", "team match list", "alliance chip" and "listing file" are defined before
  use. There is one document, so no document map applies.
- **Lens 3 (the facts that matter):** findings 5, 6, 7, 16. Figures elsewhere carry what
  they measure (the spacing table, 17 px slot, 800 px floor, 964 highest score).
- **Lens 4 (each thing explained once):** pass. The 3 px figure at 800 px appears at line
  217 and again at line 367, one sentence each; nothing longer is restated.

## Pictures checked

| Picture | Shows what the text says |
|---|---|
| home-before.png | Yes: raw `champs_div` and `einstein`, "and 2 more", 4065 with no name |
| home-after.png | Yes: Week 1 highlight 12 px past the text with "Week 1" under the "C"; Week 2 and Week 3 country lists as quoted (Week 3 has seven); Events line, "Championships", champion names; spacing consistent with the table; page about 137 px longer |
| team-empty-before.png | Yes |
| team-empty-after.png | Yes for fixes 7 (option A), 8, 10, 11; see finding 16 |
| team-list-before.png | Yes |
| team-list-after.png | Yes for fixes 9, 13, 14, 15, 16, 17; see findings 6 and 14 |
| noteworthy-before.png | Yes |
| noteworthy-after.png | **No**: check marks still present; see finding 1 |
| follow-today.png, follow-a.png, follow-a-on.png, follow-b.png, follow-c.png | Yes; option C adds about 16 px in the picture against "About 20 px" in the table, within "about" |

## House rules checked

- **Timestamps:** pass. "Fri 2026-12-11 (Pacific)", "Fri 12-11" and "Sun 2027-02-28" carry
  weekday and date, and the weekdays are right.
- **"Today" and "yesterday" as a date:** pass. "Today" is used only for what the site does
  now ("as today", the "Today" column and heading), never for a date.
- **One name per thing:** findings 8 and 9.
- **US spelling:** pass ("recognize", "centered", "color", "gray").
- **Choices:** Choice 1 has all the parts (what it is, today, three options with pictures,
  costs, recommendation, not known). Choice 2 lacks what a visitor sees: finding 5. The
  by-eye check may be a third choice not yet written as one: finding 3.
- **Body states the design as it is to be:** finding 13.
- **No time estimates or priorities:** pass.
