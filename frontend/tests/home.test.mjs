import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { homeFile, homePaths } from "../src/api/core/pageReads.ts";
import { LACKS_WINDOWS } from "../src/api/core/store.ts";
import { isBeingPlayed, isListed } from "../src/dates/beingPlayed.ts";
import {
  clock,
  championList,
  countriesText,
  eventTypeLabel,
  dateRange,
  duration,
  homeLive,
  liveStatusLine,
  isRowOpen,
  latestResult,
  listedKeys,
  matchDue,
  nextView,
  numberText,
  ordinal,
  pageState,
  planRows,
  selectRecent,
  stageView,
  teamsByCountryText,
  thousands,
  top8View,
  typesText,
  updatedLine,
  updatedStamps,
  weekFact,
  weekMonday,
  weekTypesText,
} from "../src/home/homeLogic.ts";
import {
  FOLLOW_KEY,
  dropOtherSeasons,
  readFollow,
  toggleTeam,
  writeFollow,
} from "../src/home/follow.ts";
import { PLACE_KEY, makePlaceLookup } from "../src/home/place.ts";
import { parseTraceColo, placeOfColo, visitorPlaceFrom } from "../src/home/trace.ts";
import { sessionStorageOrNull } from "../src/utils/safeStorage.ts";

const fixture = (name) =>
  JSON.parse(readFileSync(new URL(`./fixtures/home/${name}`, import.meta.url), "utf8"));
// Real 2026 data as at Sat 2026-03-21 10:30 AM PT (the approved mockup's data).
const LISTING = fixture("listing-2026-03-21.json");
const LIVE = fixture("live-2026-03-21.json");
const NOW = new Date("2026-03-21T17:30:00Z");
const NOW_S = NOW.getTime() / 1000;
const PT = "America/Los_Angeles";
const colos = JSON.parse(readFileSync(new URL("../public/data/colos.json", import.meta.url), "utf8"));

// ---------- Visitor place (amendment A5) ----------

test("the trace answer's colo is read", () => {
  const trace = "fl=29f1\nh=statbotics.popcornpenguins.com\nip=203.0.113.9\nts=1765440000.1\nvisit_scheme=https\nuag=Mozilla\ncolo=SJC\nsliver=none\nhttp=http/2\nloc=US\ntls=TLSv1.3\n";
  assert.equal(parseTraceColo(trace), "SJC");
  assert.equal(parseTraceColo("colo=lhr\r\n"), "LHR");
  assert.equal(parseTraceColo("loc=US\n"), null);
  assert.equal(parseTraceColo("colo=\n"), null);
  assert.equal(parseTraceColo("colo=<script>\n"), null);
  assert.equal(parseTraceColo(""), null);
});

test("a data center code is placed from the static table, or not at all", () => {
  assert.deepEqual(placeOfColo("SJC", colos), { lat: 37.36, lon: -121.93 });
  assert.equal(placeOfColo("ZZZ", colos), null);
  assert.equal(placeOfColo(null, colos), null);
  assert.equal(placeOfColo("SJC", null), null);
  assert.equal(placeOfColo("toString", colos), null);
  assert.equal(Object.keys(colos).length > 250, true);
});

// ---------- State from the date ----------

test("preseason until the Monday of the first event's week (2027: Sun 02-21, Mon 02-22)", () => {
  assert.equal(weekMonday("2027-02-28"), "2027-02-22");
  assert.equal(weekMonday("2027-02-22"), "2027-02-22");
  const args = { firstStartDate: "2027-02-28", listedCount: 0, nextCount: 1 };
  assert.equal(pageState({ ...args, today: "2026-12-11" }), "preseason");
  assert.equal(pageState({ ...args, today: "2027-02-21" }), "preseason");
  assert.equal(pageState({ ...args, today: "2027-02-22" }), "nothing");
  assert.equal(pageState({ ...args, today: "2027-03-01", listedCount: 3 }), "listed");
  assert.equal(pageState({ ...args, today: "2027-05-10", nextCount: 0 }), "season_over");
  // No preseason block in the listing (in season): never preseason.
  assert.equal(pageState({ ...args, firstStartDate: null, today: "2027-02-01" }), "nothing");
});

test("listed events follow each event's own time zone (2026isios, Asia/Jerusalem)", () => {
  const listing = {
    year: 2026,
    events: {
      "2026isios": { name: "FIRST Israel Off Season", start_date: "2026-12-06", end_date: "2026-12-08", timezone: "Asia/Jerusalem", teams: [] },
    },
  };
  // Tue 12-08 23:30 in Israel is 21:30 UTC: still being played.
  assert.deepEqual(listedKeys(listing, new Date("2026-12-08T21:30:00Z"), 2026, isListed), ["2026isios"]);
  // Wed 12-09 00:30 in Israel, still Tue 12-08 in UTC and in California: no longer listed.
  assert.deepEqual(listedKeys(listing, new Date("2026-12-08T22:30:00Z"), 2026, isListed), []);
  // Another season is never listed.
  assert.deepEqual(listedKeys(listing, new Date("2026-12-08T21:30:00Z"), 2027, isListed), []);
});

test("all 44 events of the busy Saturday are listed", () => {
  assert.equal(listedKeys(LISTING, NOW, 2026, isListed).length, 44);
});

// ---------- Rows open at first ----------

const plan = (follow, place) =>
  planRows({
    keys: listedKeys(LISTING, NOW, 2026, isListed),
    events: LISTING.events,
    followEvents: follow.events,
    followTeams: follow.teams,
    place,
    now: NOW,
    isBeingPlayed,
  });

test("the approved picture: SunDome followed, then the three nearest San Jose", () => {
  const p = plan({ events: ["2026wayak"], teams: [6238] }, placeOfColo("SJC", colos));
  assert.deepEqual(p.open, ["2026wayak", "2026casac", "2026calas", "2026casnd"]);
  assert.deepEqual(p.order.slice(0, 4), p.open);
  const rest = p.order.slice(4).map((k) => LISTING.events[k].name);
  assert.deepEqual(rest, rest.slice().sort((a, b) => (a < b ? -1 : a > b ? 1 : 0)));
  assert.equal(p.order.length, 44);
});

test("a trace or data center table that cannot be read or parsed gives no place, and nothing throws", async () => {
  // D10: the home page's visitor place is a nicety; without it the page shows no place.
  const TRACE = "fl=1\nh=statbotics.example\ncolo=SJC\n";
  const site = (answers) => async (url) => {
    const a = answers[url];
    if (a instanceof Error) throw a;
    return { ok: a.status === 200, text: async () => a.body };
  };
  const good = { "/cdn-cgi/trace": { status: 200, body: TRACE }, "/data/colos.json": { status: 200, body: JSON.stringify(colos) } };
  assert.deepEqual(await visitorPlaceFrom(site(good)), placeOfColo("SJC", colos));
  const cases = {
    "trace offline": { ...good, "/cdn-cgi/trace": new TypeError("Failed to fetch") },
    "table offline": { ...good, "/data/colos.json": new TypeError("Failed to fetch") },
    "trace refused": { ...good, "/cdn-cgi/trace": { status: 403, body: "" } },
    "table missing": { ...good, "/data/colos.json": { status: 404, body: "<html>" } },
    "table unparsable": { ...good, "/data/colos.json": { status: 200, body: "{not json" } },
    "trace without colo": { ...good, "/cdn-cgi/trace": { status: 200, body: "h=x\n" } },
  };
  for (const [name, answers] of Object.entries(cases)) {
    assert.equal(await visitorPlaceFrom(site(answers)), null, name);
  }
});

// ---------- The place kept for the visit (R3.4) ----------

function memorySession() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    raw: m,
  };
}

test("the place found is kept in session storage and used by every later page of the visit", async () => {
  const session = memorySession();
  let lookups = 0;
  const find = async () => {
    lookups += 1;
    return { lat: 37.36, lon: -121.93 };
  };
  const first = makePlaceLookup(find, () => session);
  assert.equal(first.known(), null, "nothing kept before the first lookup");
  // Two pages asking at once (the home page and the Events page) share one lookup.
  const [a, b] = await Promise.all([first.lookup(), first.lookup()]);
  assert.deepEqual(a, { lat: 37.36, lon: -121.93 });
  assert.deepEqual(b, a);
  assert.equal(lookups, 1);
  assert.deepEqual(JSON.parse(session.raw.get(PLACE_KEY)), { lat: 37.36, lon: -121.93 });
  // The next page of the visit (a new page load): known at once, no lookup.
  const next = makePlaceLookup(find, () => session);
  assert.deepEqual(next.known(), { lat: 37.36, lon: -121.93 });
  assert.deepEqual(await next.lookup(), { lat: 37.36, lon: -121.93 });
  assert.equal(lookups, 1);
});

test("a lookup that finds no place keeps nothing; a bad kept value is not a place", async () => {
  const session = memorySession();
  const none = makePlaceLookup(async () => null, () => session);
  assert.equal(await none.lookup(), null);
  assert.equal(session.raw.has(PLACE_KEY), false);
  for (const bad of ['{"lat":"x","lon":1}', "[1,2]", "{not json", '{"lat":1}', "null"]) {
    session.setItem(PLACE_KEY, bad);
    assert.equal(makePlaceLookup(async () => null, () => session).known(), null, bad);
  }
});

test("storage blocked: the place is looked up on each page and nothing throws", async () => {
  const blocked = {
    get sessionStorage() {
      throw new DOMException("The operation is insecure.", "SecurityError");
    },
  };
  assert.equal(sessionStorageOrNull(blocked), null);
  let lookups = 0;
  const find = async () => {
    lookups += 1;
    return { lat: 1, lon: 2 };
  };
  const page1 = makePlaceLookup(find, () => sessionStorageOrNull(blocked));
  assert.deepEqual(await page1.lookup(), { lat: 1, lon: 2 });
  const page2 = makePlaceLookup(find, () => sessionStorageOrNull(blocked));
  assert.equal(page2.known(), null);
  await page2.lookup();
  assert.equal(lookups, 2);
});

test("without a place, only follows open", () => {
  const p = plan({ events: ["2026wayak"], teams: [] }, null);
  assert.deepEqual(p.open, ["2026wayak"]);
  assert.deepEqual(plan({ events: [], teams: [] }, null).open, []);
});

test("followed teams' events come first, then followed events; more than four are pinned", () => {
  // 254 is at no listed event; 1678 is at Sacramento.
  const p = plan(
    { events: ["2026wayak", "2026arli", "2026ohcl", "2026hiho", "2026txhou"], teams: [1678, 254] },
    placeOfColo("SJC", colos)
  );
  assert.equal(p.open[0], "2026casac");
  assert.equal(p.open.length, 4);
  assert.equal(p.pinned.length, 2);
  assert.deepEqual(p.order.slice(0, 6), p.open.concat(p.pinned));
});

test("a team followed on its team page opens its event's row on the home page", () => {
  // The team page's Follow button and the home page share one stored state.
  const data = {};
  const storage = { getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => (data[k] = v) };
  writeFollow(storage, toggleTeam(readFollow(storage), 1678));
  assert.deepEqual(Object.keys(data), [FOLLOW_KEY]);
  const onHome = dropOtherSeasons(readFollow(storage), 2026);
  assert.deepEqual(plan(onHome, null).open, ["2026casac"]);
});

test("events being played come before events not started within a step", () => {
  // 2026tuhc has not started (Wed); 2026wayak is being played.
  const p = plan({ events: ["2026tuhc", "2026wayak"], teams: [] }, null);
  assert.equal(LISTING.events["2026tuhc"].start_date > "2026-03-21", true);
  assert.deepEqual(p.open, ["2026wayak", "2026tuhc"]);
});

test("a reader's own open or close overrides the starting rule", () => {
  const p = plan({ events: ["2026wayak"], teams: [] }, null);
  assert.equal(isRowOpen("2026wayak", p, {}), true);
  assert.equal(isRowOpen("2026wayak", p, { "2026wayak": "closed" }), false);
  assert.equal(isRowOpen("2026arli", p, { "2026arli": "open" }), true);
  assert.equal(isRowOpen("2026arli", p, {}), false);
});

// ---------- Results ----------

// TBA's /event/2026isios/matches/simple, recorded Tue 2026-12-08 00:35 UTC, as match rows.
function isiosRows(cutAfter) {
  const raw = fixture("tba-2026isios-matches-simple-20261208T003558.json");
  return raw
    .filter((m) => m.comp_level === "qm")
    .map((m) => {
      const played = m.alliances.red.score >= 0 && (cutAfter === undefined || m.match_number <= cutAfter);
      return {
        key: m.key, name: `Quals ${m.match_number}`,
        red: m.alliances.red.team_keys.map((t) => Number(t.slice(3))),
        blue: m.alliances.blue.team_keys.map((t) => Number(t.slice(3))),
        red_alliance: null, blue_alliance: null,
        red_score: played ? m.alliances.red.score : null,
        blue_score: played ? m.alliances.blue.score : null,
        winner: played ? m.winning_alliance || "tie" : null,
        pred_winner: null, red_win_prob: null, red_score_pred: null, blue_score_pred: null,
        time: m.time, predicted_time: m.predicted_time, status: played ? "Completed" : "Upcoming",
      };
    });
}

test("result not in yet: Quals 41 stays until three later matches have results (2026isios)", () => {
  // As recorded: Quals 41 has no score though Quals 42 to 50 have theirs; it has dropped out.
  const now = selectRecent(isiosRows());
  assert.deepEqual(now.results.map((m) => m.name), ["Quals 50", "Quals 49", "Quals 48"]);
  assert.deepEqual(now.pending, []);
  // The same answer as it stood when Quals 43 was the latest result.
  const then = selectRecent(isiosRows(43));
  assert.deepEqual(then.results.map((m) => m.name), ["Quals 43", "Quals 42", "Quals 40"]);
  assert.deepEqual(then.pending.map((m) => m.name), ["Quals 41"]);
  // And when Quals 44 had come in: three later results, so it drops out.
  assert.deepEqual(selectRecent(isiosRows(44)).pending, []);
});

test("the latest result: winning alliance, winner's score first, prediction mark", () => {
  const r = latestResult(LIVE.events["2026wayak"].recent);
  assert.deepEqual(r, {
    name: "Quals 51", side: "red", teams: [2926, 3218, 1595], winScore: 208, loseScore: 122, correct: true,
  });
  const blue = latestResult([{ ...LIVE.events["2026wayak"].recent[0], winner: "blue", red_score: 100, blue_score: 150 }]);
  assert.equal(blue.side, "blue");
  assert.equal(blue.winScore, 150);
  assert.equal(blue.correct, false);
  assert.equal(latestResult([]), null);
});

// ---------- Row text ----------

test("stage text", () => {
  const ev = LISTING.events["2026wayak"];
  assert.deepEqual(stageView(LIVE.events["2026wayak"], ev, "2026-03-21"), { text: "Quals 51 of 54", pct: 94 });
  assert.deepEqual(stageView(LIVE.events["2026arli"], LISTING.events["2026arli"], "2026-03-21"), { text: "Alliance selection", pct: 100 });
  assert.deepEqual(stageView(LIVE.events["2026tuhc"], LISTING.events["2026tuhc"], "2026-03-21"), { text: "Starts Wed", pct: null });
  assert.deepEqual(stageView(LIVE.events["2026calas"], LISTING.events["2026calas"], "2026-03-21"), { text: "Not started", pct: 0 });
  assert.deepEqual(stageView({ ...LIVE.events["2026wayak"], stage: "finished" }, ev, "2026-03-21"), { text: "Finished", pct: 100 });
});

test("next text: the next match, a break, overnight, playoffs, no schedule", () => {
  assert.deepEqual(nextView(LIVE.events["2026wayak"], NOW_S, PT), { text: "Quals 52 at 10:33 AM", brk: false });
  assert.deepEqual(nextView(LIVE.events["2026casnd"], NOW_S, PT), { text: "Break, Quals 3 at 10:52 AM", brk: true });
  const sel = nextView(LIVE.events["2026arli"], NOW_S, PT);
  assert.equal(sel.text.startsWith("Playoffs about "), true);
  assert.deepEqual(nextView(LIVE.events["2026tuhc"], NOW_S, PT), { text: "Schedule not posted yet", brk: false });
  const tomorrow = { ...LIVE.events["2026wayak"], upcoming: [{ ...LIVE.events["2026wayak"].upcoming[0], predicted_time: NOW_S + 22 * 3600 }] };
  assert.deepEqual(nextView(tomorrow, NOW_S, PT), { text: "Break until Sun 8:30 AM", brk: true });
  assert.equal(nextView({ ...LIVE.events["2026wayak"], stage: "finished" }, NOW_S, PT), null);
});

test("Top 8: by rank with records, by EPA before a ranking; followed teams marked or added", () => {
  const ranked = top8View(LIVE.events["2026wayak"], [9450, 4125]);
  assert.equal(ranked.title, "Top 8 by rank");
  assert.equal(ranked.rows.length, 8);
  assert.deepEqual(ranked.rows[0], { team: 5468, pos: 1, rank: 1, record: "10-1-0", epa: 179.1, followed: false });
  assert.equal(ranked.rows.find((r) => r.team === 9450).followed, true);
  assert.deepEqual(ranked.extra.map((r) => r.team), [4125]);
  const pre = top8View(LIVE.events["2026tuhc"], []);
  assert.equal(pre.title, "Top 8 by EPA");
  assert.equal(pre.rows[0].record, null);
  assert.equal(top8View({ ...LIVE.events["2026wayak"], stage: "playoffs" }, []).title, "Top 8 after quals");
});

test("a null EPA in a ranking row is drawn as a dash, never formatted", () => {
  // The builder sends Normalized EPA before the season's first match, an optional column.
  const ev = LIVE.events["2026tuhc"];
  const withNull = { ...ev, ranking: ev.ranking.map((r, i) => (i === 0 ? [r[0], r[1], r[2], r[3], r[4], null, r[6]] : r)) };
  const v = top8View(withNull, []);
  assert.equal(v.rows[0].epa, null);
  assert.equal(numberText(v.rows[0].epa, 1), "–");
  assert.equal(numberText(v.rows[1].epa, 1), v.rows[1].epa.toFixed(1));
  assert.equal(numberText(1412.04, 0), "1412");
  assert.equal(numberText(undefined, 1), "–");
  assert.equal(numberText(NaN, 1), "–");
  assert.equal(numberText("12", 1), "–");
});

test("counts and places from the files: a missing number is a dash", () => {
  assert.equal(thousands(3838), "3,838");
  assert.equal(thousands(null), "–");
  assert.equal(thousands(undefined), "–");
  assert.equal(ordinal(null), "–");
  assert.equal(teamsByCountryText({ USA: 2971, Canada: null }), "USA 2,971 · Canada –");
});

test("nothing listed: the events-that-week line, as the approved mockup draws it", () => {
  const weeks = [
    { week: 1, first_start: "2027-02-26", last_start: "2027-02-28", events: 25, types: {}, countries: [] },
    { week: 2, first_start: "2027-03-04", last_start: "2027-03-06", events: 1, types: {}, countries: [] },
  ];
  assert.deepEqual(weekFact({ week: 1, start_date: "2027-02-26" }, weeks), ["Week 1", "25 events, this one first"]);
  assert.deepEqual(weekFact({ week: 1, start_date: "2027-02-28" }, weeks), ["Week 1", "25 events"]);
  assert.deepEqual(weekFact({ week: 2, start_date: "2027-03-04" }, weeks), ["Week 2", "1 event, this one first"]);
  // The listing's weeks hold every week of the season; an event whose week is not among
  // them, or that has no week, gets no line.
  assert.equal(weekFact({ week: 3, start_date: "2027-03-11" }, weeks), null);
  assert.equal(weekFact({ week: null, start_date: "2027-03-11" }, weeks), null);
});

// Review M1: a listing without `weeks` (stored by a build before the writer had them) is
// missing data, as a file without its windows is: the store neither draws nor keeps it,
// so a stored one is read again and an answer without them is the status line.
test("a home listing without its weeks is judged as lacking its windows", () => {
  const listing = homeFile(homePaths.listing).freshness;
  assert.equal(listing.windows({ unsettled: [[1, 2]] }), LACKS_WINDOWS);
  assert.deepEqual(listing.windows({ unsettled: [[1, 2]], weeks: [] }), [[1, 2]]);
  assert.equal(listing.windows({ weeks: [] }), LACKS_WINDOWS);
  // The live file has no weeks and needs none.
  assert.deepEqual(homeFile(homePaths.live).freshness.windows({ unsettled: [] }), []);
});

// ---------- Updated line ----------

test("the Updated line's three states", () => {
  const keys = listedKeys(LISTING, NOW, 2026, isListed);
  const base = { changedAt: "2026-03-21T17:28:00+00:00", checkedAt: "2026-03-21T17:29:00+00:00", nowSeconds: NOW_S, timeZone: PT, active: true };
  assert.deepEqual(updatedLine({ ...base, due: matchDue(LIVE, keys, NOW_S) }), { tone: "green", text: "Updated 10:28 AM, 2 min ago" });
  // No result for 47 minutes while a match was due; the last check 2 minutes ago.
  const quiet = { ...base, changedAt: "2026-03-21T16:43:00+00:00", checkedAt: "2026-03-21T17:28:00+00:00" };
  assert.deepEqual(updatedLine({ ...quiet, due: true }), { tone: "amber", text: "Checked 2 min ago. No new results for 47 min." });
  assert.equal(updatedLine({ ...quiet, due: false }).tone, "green");
  // No successful check for 15 minutes.
  assert.deepEqual(updatedLine({ ...base, checkedAt: "2026-03-21T17:12:00+00:00", due: false }), {
    tone: "amber", text: "Not checked since 10:12 AM. Results may be behind.",
  });
  assert.equal(updatedLine({ ...base, changedAt: null, due: false }), null);
  // No event being played (preseason, overnight): the live file is not rewritten, so its
  // stamps are not judged.
  assert.deepEqual(
    updatedLine({ ...base, checkedAt: "2026-03-21T10:00:00+00:00", changedAt: "2026-03-21T09:00:00+00:00", due: true, active: false }),
    { tone: "green", text: "Updated 2:00 AM, 8 h 30 min ago" }
  );
});

test("the live parts' status line is reported with the live file's path and the answer's status", () => {
  // Seeing-ship review, finding 5: the home page's status lines were not reported at all.
  assert.equal(liveStatusLine({ status: "ok" }, false), null);
  assert.equal(liveStatusLine(null, true), null);
  assert.deepEqual(liveStatusLine({ status: "missing", path: "home/live", httpStatus: 503 }, true), {
    path: "home/live",
    httpStatus: 503,
  });
  assert.deepEqual(liveStatusLine({ status: "missing", path: "home/live" }, true), {
    path: "home/live",
    httpStatus: null,
  });
  // Read, but another season's file.
  assert.deepEqual(liveStatusLine({ status: "ok" }, true), { path: "home/live", httpStatus: 200 });
});

test("the live file unreadable: the listing still shows, the live parts and the Updated line do not", () => {
  const ok = { status: "ok", data: LIVE };
  const missing = { status: "missing", path: "home/live" };
  // Still loading: not a failure.
  assert.deepEqual(homeLive({ status: "ok", data: LISTING }, null), { data: null, failed: false });
  assert.deepEqual(homeLive({ status: "ok", data: LISTING }, ok), { data: LIVE, failed: false });
  assert.deepEqual(homeLive({ status: "ok", data: LISTING }, missing), { data: null, failed: true });
  // A live file of another season is no live file for this listing.
  assert.deepEqual(homeLive({ status: "ok", data: LISTING }, { status: "ok", data: { ...LIVE, year: 2025 } }), {
    data: null,
    failed: true,
  });
  // In the states drawn from the live file, its stamps alone make the Updated line: never
  // the listing file's, so a page without results is never green.
  for (const state of ["listed", "nothing"]) {
    assert.deepEqual(updatedStamps(state, LISTING, { data: null, failed: true }), { changedAt: null, checkedAt: null });
    assert.deepEqual(updatedStamps(state, LISTING, { data: null, failed: false }), { changedAt: null, checkedAt: null });
    assert.deepEqual(updatedStamps(state, LISTING, { data: LIVE, failed: false }), {
      changedAt: LIVE.changed_at,
      checkedAt: LIVE.checked_at,
    });
  }
  assert.equal(updatedLine({ ...updatedStamps("listed", LISTING, { data: null, failed: true }), nowSeconds: NOW_S, due: false, active: true }), null);
  // Preseason and the season's end show only the listing file: its stamp as before.
  assert.deepEqual(updatedStamps("preseason", LISTING, { data: null, failed: true }), {
    changedAt: LISTING.changed_at,
    checkedAt: null,
  });
});

test("a match is due when a listed event's next start has passed", () => {
  const keys = ["2026wayak"];
  assert.equal(matchDue(LIVE, keys, NOW_S), false);
  assert.equal(matchDue(LIVE, keys, NOW_S + 3600), true);
  assert.equal(matchDue(null, keys, NOW_S), false);
});

// ---------- Preseason text ----------

test("preseason text helpers", () => {
  assert.equal(clock(1774114200, PT), "10:30 AM");
  assert.equal(duration(47 * 60), "47 min");
  assert.equal(duration(65 * 60), "1 h 5 min");
  assert.equal(duration(26 * 3600), "1 day");
  assert.equal(duration(80 * 3600), "3 days");
  assert.equal(ordinal(124), "124th");
  assert.equal(ordinal(1), "1st");
  assert.equal(ordinal(12), "12th");
  assert.equal(ordinal(22), "22nd");
  assert.equal(dateRange("2027-02-28", "2027-03-06"), "Sun 02-28 to Sat 03-06");
  assert.equal(dateRange("2027-04-28", "2027-04-28"), "Wed 04-28");
  // The file's own type names (the backend's EventType): championship events are not counted out.
  assert.equal(
    typesText({ regional: 61, district: 129, district_cmp: 25, champs_div: 8, einstein: 1 }),
    "61 regionals, 129 district events, 25 district championships"
  );
  assert.equal(weekTypesText({ regional: 7, district: 18 }), "18 district, 7 regional");
  assert.equal(weekTypesText({ champs_div: 8, einstein: 1 }), "Championships");
  assert.equal(weekTypesText({ district_cmp: 2, einstein: 1 }), "Championships, 2 district championships");
  assert.equal(
    countriesText(["USA", "Brazil", "China", "Israel", "Mexico", "Chile", "Japan"]),
    "USA, Brazil, China, Israel, Mexico, Chile, Japan"
  );
  assert.equal(
    teamsByCountryText({ USA: 2971, Türkiye: 257, Canada: 183, Mexico: 88, Israel: 71, Brazil: 69, China: 120, Chile: 79 }),
    "USA 2,971 · Türkiye 257 · Canada 183 · China 120 · Mexico 88 · Chile 79 · others 140"
  );
});

// The backend's EventType values, read from its source: a type the page cannot name
// would be printed raw (the "8 champs_div, 1 einstein" defect).
test("every event type the backend can write has a name on the home page", () => {
  const enums = readFileSync(new URL("../../backend/src/types/enums.py", import.meta.url), "utf8");
  const body = enums.split("class EventType")[1].split("\n    def ")[0];
  const types = [...body.matchAll(/= "([a-z_]+)"/g)].map((m) => m[1]);
  assert.ok(types.includes("champs_div") && types.includes("einstein") && types.length >= 7);
  for (const t of types) {
    for (const text of [typesText({ [t]: 2 }), weekTypesText({ [t]: 2 })]) {
      assert.ok(!/[a-z]_[a-z]|einstein|invalid/.test(text), `${t} printed raw: ${text}`);
    }
    if (t !== "invalid") assert.ok(eventTypeLabel(t), `no label for ${t}`);
  }
});

test("champions: names from the file, else the page's lookup, else the number alone", () => {
  assert.deepEqual(
    championList({ teams: [4065, 4414], names: ["Nerds of Prey", "HighTide"] }, {}),
    [{ team: 4065, name: "Nerds of Prey" }, { team: 4414, name: "HighTide" }]
  );
  assert.deepEqual(
    championList({ teams: [4065, 4414] }, { 4414: "HighTide" }),
    [{ team: 4065, name: "" }, { team: 4414, name: "HighTide" }]
  );
});
