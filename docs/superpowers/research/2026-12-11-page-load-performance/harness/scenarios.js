// The scenarios of the matrix and the predicate that means "content drawn" for each.
// A predicate is a JavaScript expression evaluated in the page (see initscript.js for
// __M, the main column; __P, exact path; __Pre, path prefix; __T, a text test on the
// main column). It is checked inside a MutationObserver on every DOM change.

const PRED = {
  home: `__P('/') && __M().querySelector('section b') && __T(/rookie teams/)`,
  teams: `__P('/teams') && __M().querySelector('tbody tr a[href^="/team/"]')`,
  team: `__Pre('/team/') && __T(/Worldwide/)`,
  // After the performance build: tabs mount when opened, so an event page opened at its Qual
  // Matches tab no longer holds the hidden Insights table (the match table is made of divs,
  // not table rows). Its first view is drawn when the match rows with their links are.
  event: `__Pre('/event/') && ((__M().querySelector('tbody tr') && __T(/Team Insights|Match Predictions/)) || (__T(/Match Predictions/) && __M().querySelector('a[href^="/match/"]')))`,
  match: `__Pre('/match/') && __M().querySelector('tbody tr') && __T(/Win Probability/)`,
  events: `__P('/events') && __M().querySelector('a[href^="/event/"]')`,
  matches: `__P('/matches') && (__M().querySelector('a[href^="/match/"]') || __T(/No upcoming matches|No noteworthy/))`,
  compare: `__P('/compare') && __M().querySelector('svg') && __T(/Total EPA/)`,
  blog: `__P('/blog') && __M().querySelector('a[href^="/blog/"]')`,
  blogPost: `__Pre('/blog/') && __T(/Elo rating system/)`,
  docsApi: `__P('/docs/api') && __T(/Base address/)`,
  docsFrame: `window.__perf.iframeLoaded !== null`,
  notFoundPage: `__T(/Page not found/)`,
  notFoundTeam: `__T(/Team not found/)`,
};

const FOCUS = ["home", "teams", "team", "event", "match"];

// id, page kind, address, predicate. "focus" is derived from the page kind.
const SCENARIOS = [
  { id: "home", kind: "home", path: "/", pred: PRED.home, note: "off-season (pre-2027) state" },
  { id: "teams-2027", kind: "teams", path: "/teams", pred: PRED.teams, note: "current season 2027, default" },
  { id: "teams-2026", kind: "teams", path: "/teams?year=2026", pred: PRED.teams, note: "past season 2026" },
  { id: "team-254", kind: "team", path: "/team/254", pred: PRED.team, note: "long-lived team, default (2027)" },
  { id: "team-6238", kind: "team", path: "/team/6238", pred: PRED.team, note: "the owner's team, default (2027)" },
  { id: "team-10500", kind: "team", path: "/team/10500", pred: PRED.team, note: "little history (first season 2026)" },
  { id: "team-254-2024", kind: "team", path: "/team/254/2024", pred: PRED.team, note: "past year, hist/ file" },
  // Added for Ship 3: a past season of a team with no current-season record (its team/{n}
  // was missing before Ship 3).
  { id: "team-6631-2024", kind: "team", path: "/team/6631/2024", pred: PRED.team, note: "inactive team, past year, hist/ file" },
  { id: "event-2026casnf", kind: "event", path: "/event/2026casnf", pred: PRED.event, note: "finished 2026 district event, 38 teams" },
  { id: "event-2026new", kind: "event", path: "/event/2026new", pred: PRED.event, note: "2026 championship division (Newton)" },
  { id: "event-2024casj", kind: "event", path: "/event/2024casj", pred: PRED.event, note: "past year (2024), hist/ file" },
  { id: "event-2026cc", kind: "event", path: "/event/2026cc", pred: PRED.event, note: "2026 offseason event (Chezy Champs)" },
  {
    id: "event-2026casnf-simulation",
    kind: "event",
    path: "/event/2026casnf#simulation",
    pred: `__Pre('/event/') && location.hash === '#simulation' && __M().querySelector('tbody tr') && __T(/entire event is simulated/)`,
    settleExtra: 5000,
    focus: false,
    sim: true,
    note: "Simulation tab by address; the worker's results are timed separately",
  },
  { id: "match-2026casnf_qm1", kind: "match", path: "/match/2026casnf_qm1", pred: PRED.match, note: "2026 qualification match" },
  { id: "match-2026casnf_sf1m1", kind: "match", path: "/match/2026casnf_sf1m1", pred: PRED.match, note: "2026 playoff match" },
  { id: "match-2024casj_qm1", kind: "match", path: "/match/2024casj_qm1", pred: PRED.match, note: "past year (2024) match" },
  { id: "events", kind: "events", path: "/events", pred: PRED.events, note: "default (2027)" },
  { id: "matches", kind: "matches", path: "/matches", pred: PRED.matches, note: "default (2027, Upcoming tab)" },
  { id: "compare", kind: "compare", path: "/compare", pred: PRED.compare, note: "no team chosen" },
  { id: "blog", kind: "blog", path: "/blog", pred: PRED.blog, note: "index" },
  { id: "blog-epa", kind: "blog", path: "/blog/epa", pred: PRED.blogPost, note: "one post" },
  { id: "docs-api", kind: "docs", path: "/docs/api", pred: PRED.docsApi, note: "" },
  { id: "docs-python", kind: "docs", path: "/docs/python", pred: PRED.docsFrame, note: "frame of readthedocs.io" },
  { id: "docs-rest", kind: "docs", path: "/docs/rest", pred: PRED.docsFrame, note: "frame of the mirror's server" },
  { id: "notfound-page", kind: "not-found", path: "/no-such-page", pred: PRED.notFoundPage, note: "address that does not exist" },
  { id: "notfound-team", kind: "not-found", path: "/team/99999", pred: PRED.notFoundTeam, note: "team that does not exist" },
];
for (const s of SCENARIOS) if (s.focus === undefined) s.focus = FOCUS.includes(s.kind);

// In-page actions: start at an address, wait for content drawn, then act; the timer
// starts at the action. "sim" waits for the simulation worker to go quiet.
const ACTIONS = [
  {
    id: "compare-254",
    kind: "compare",
    path: "/compare",
    pred: PRED.compare,
    act: { type: "choose-team", team: "254" },
    after: `__P('/compare') && __M().querySelectorAll('svg path[stroke-width]').length > 0 && __T(/254/)`,
    note: "compare, team 254 chosen in This Year",
  },
];

// In-site moves: the source page is loaded cold; each step is timed from its click (or
// history.back) to content drawn on its target.
const INSITE = [
  { id: "insite-home-teams", from: "/", fromPred: PRED.home, steps: [{ sel: 'a[href="/teams"]', inMain: true, pred: PRED.teams }] },
  { id: "insite-teams-team", from: "/teams", fromPred: PRED.teams, steps: [{ sel: 'a[href="/team/254/2027"]', inMain: true, pred: PRED.team }] },
  { id: "insite-team-event", from: "/team/254/2026", fromPred: PRED.team, steps: [{ sel: 'a[href="/event/2026casnv"]', inMain: true, pred: PRED.event }] },
  {
    id: "insite-event-match-back",
    from: "/event/2026casnv#qual-matches",
    fromPred: PRED.event,
    steps: [
      { name: "event-match", sel: 'a[href="/match/2026casnv_qm1"]', inMain: true, pred: PRED.match },
      { name: "match-event-back", back: true, pred: PRED.event },
    ],
  },
  // Added after the performance build: the owner's common paths of the report's section
  // 2.2, from a current-season event (team pages of the current season, fresh) and from a
  // past event of the trailing season (team pages settled). "→ the same team → a different
  // team" is taken from the event page each time, by going back to it in between.
  {
    id: "insite-ev27-path",
    from: "/event/2027casnf",
    fromPred: PRED.event,
    steps: [
      { name: "ev27-team", sel: 'a[href="/team/254/2027"]', inMain: true, pred: PRED.team },
      { name: "ev27-team-back", back: true, pred: PRED.event },
      { name: "ev27-same-team", sel: 'a[href="/team/254/2027"]', inMain: true, pred: PRED.team },
      { name: "ev27-same-team-back", back: true, pred: PRED.event },
      { name: "ev27-other-team", sel: 'a[href="/team/581/2027"]', inMain: true, pred: PRED.team },
    ],
  },
  {
    id: "insite-ev26-path",
    from: "/event/2026casnf",
    fromPred: PRED.event,
    steps: [
      { name: "ev26-team", sel: 'a[href="/team/1323/2026"]', inMain: true, pred: PRED.team },
      { name: "ev26-team-back", back: true, pred: PRED.event },
      { name: "ev26-same-team", sel: 'a[href="/team/1323/2026"]', inMain: true, pred: PRED.team },
      { name: "ev26-same-team-back", back: true, pred: PRED.event },
      { name: "ev26-other-team", sel: 'a[href="/team/5940/2026"]', inMain: true, pred: PRED.team },
    ],
  },
];

// The contained cells (contained.mjs): every entry path of the season-file design's table
// ("Every entry path", docs/superpowers/specs/2026-12-23-season-file-design-details.md),
// over the page suite's fixture seasons (frontend/tests/pages/makeFixtures.mjs) at its clock
// T0: 2027aaa unsettled, 2027bbb settled in the current season, 2024casj past, team 254 entered
// in both 2027 events.
//
// A load scenario's modes, in one browser context, in this order:
//   cold    a new context (empty store, cache and hints), the clock at T0;
//   inside  a reload with the clock at T0 + 30 s: inside the fresh period, hint current;
//   after   a reload with the page's clock 61 s on: past the fresh period, hint expired
//           (for a settled or past page: its stored copy drawn, the background check after).
// A move: the source page loaded cold, then the visitor's step (a router move, as a click on
// a link makes it, or a choice in a menu), timed from the step. Compare's All Time chart is
// drawn only once a team is chosen, so its cells are timed from the choice.
//
// `expect`: the requests the fake data address receives in each mode, before content drawn
// and after it until the page is quiet, for the earlier build ("Today" in the design's table)
// and what the new build adds ("Added"). Tokens:
//   manifest           the index;
//   live/<path>        the live copy of a logical path;
//   v:<path>           the versioned or past-season (hist/) file a logical path resolves to;
//   part:<start>       the team part file of the index's team_parts;
//   "<token> 404"      answered 404;
//   "?<token>"         may be sent (a race the design allows: the probe's versioned file once
//                      its live copy has answered 200, a copy the browser's cache answers);
//   "<a>|<b>"          at least one of them is sent.
const SF = {
  live: "live/season_figures/2027",
  liveOrIndex: "live/season_figures/2027|v:season_figures/2027",
  past: "v:season_figures/2024",
  part0: "v:team_figures/2027.part=0",
};
const none = { before: [], after: [] };
const same = (earlier) => ({ earlier, added: none });

const CONTAINED_PRED = {
  event: PRED.event,
  match: PRED.match,
  team: PRED.team,
  home: PRED.home,
  teams: PRED.teams,
  events: PRED.events,
  records: `__Pre('/records') && !!document.querySelector('[data-records-drawn]')`,
  summary: `__Pre('/team/') && __T(/Years Summary/) && __M().querySelector('tbody tr')`,
  compareTab: `__P('/compare') && !!__M().querySelector("input[id^='react-select-team-select-input']")`,
  // The All Time chart always draws its baseline; a chosen team's line is a second line.
  compareChart: `__P('/compare') && __M().querySelectorAll('svg path[fill="none"][stroke-width]').length >= 2`,
};

const liveEvent = (key) => ({
  cold: {
    earlier: { before: [`live/event/${key}`, "manifest"], after: [] },
    added: { before: [SF.live], after: [] },
  },
  inside: same(none),
  after: {
    earlier: { before: [`live/event/${key}`], after: [] },
    added: { before: [SF.live], after: [] },
  },
});

// A settled or past page reloaded past the minute: its stored copy drawn, then the background
// check reads the index (and nothing more while the index names the copy's address). A read
// the store's head start let go to the network reads the index before content drawn instead,
// and the check shares that read: the index in either phase (a token holds one phase, so
// both are optional; the cold load already shows the index read).
const settledReload = same({ before: ["?manifest"], after: ["?manifest"] });

const pastEvent = (key) => ({
  cold: {
    earlier: { before: ["manifest", `v:event/${key}`], after: [] },
    added: { before: [SF.past], after: [] },
  },
  inside: same(none),
  after: settledReload,
});

const CONTAINED = [
  { id: "event-live", path: "/event/2027aaa", pred: CONTAINED_PRED.event, modes: liveEvent("2027aaa"), note: "unsettled event", openCase: true },
  { id: "match-live", path: "/match/2027aaa_qm1", pred: CONTAINED_PRED.match, modes: liveEvent("2027aaa"), note: "match of an unsettled event" },
  {
    id: "event-settled",
    path: "/event/2027bbb",
    pred: CONTAINED_PRED.event,
    note: "settled event of a live season: the probe",
    modes: {
      cold: {
        earlier: { before: ["live/event/2027bbb 404", "manifest", "v:event/2027bbb"], after: [] },
        added: { before: [SF.live, "?v:season_figures/2027"], after: [] },
      },
      inside: same(none),
      after: settledReload,
    },
  },
  { id: "event-past", path: "/event/2024casj", pred: CONTAINED_PRED.event, modes: pastEvent("2024casj"), note: "past season's event" },
  { id: "match-past", path: "/match/2024casj_qm1", pred: CONTAINED_PRED.match, modes: pastEvent("2024casj"), note: "past season's match" },
  {
    id: "team-254",
    path: "/team/254",
    pred: CONTAINED_PRED.team,
    note: "current-season team page",
    modes: {
      cold: {
        earlier: {
          before: ["live/team_years/2027.part=0", "manifest", "part:0", "v:team/254", "live/event/2027aaa", "v:event/2027bbb"],
          after: [],
        },
        // The season figures file with the event files, neither awaited (before or after
        // content drawn); the team figures part once content is drawn.
        added: { before: ["?" + SF.live, "?v:season_figures/2027"], after: ["?" + SF.live, "?v:season_figures/2027", SF.part0] },
      },
      inside: same(none),
      after: {
        earlier: { before: ["live/team_years/2027.part=0", "manifest", "live/event/2027aaa"], after: [] },
        added: { before: ["?" + SF.live], after: ["?" + SF.live, "?" + SF.part0] },
      },
    },
  },
  // The cells that must not change, as a check.
  { id: "home", path: "/", pred: CONTAINED_PRED.home, modes: { cold: same({ before: ["home/listing", "home/live"], after: [] }) } },
  // The Teams page fetches the full season after content drawn.
  { id: "teams", path: "/teams", pred: CONTAINED_PRED.teams, modes: { cold: same({ before: ["live/team_years/2027.limit=100.metric=epa"], after: ["manifest", "v:team_years/2027"] }) } },
  { id: "events", path: "/events", pred: CONTAINED_PRED.events, modes: { cold: same({ before: ["manifest", "v:events/2027"], after: [] }) } },
  { id: "records", path: "/records", pred: CONTAINED_PRED.records, modes: { cold: same({ before: ["records/2027/holders"], after: [] }) } },
  { id: "team-254-2024", path: "/team/254/2024", pred: CONTAINED_PRED.team, modes: { cold: same({ before: ["manifest", "v:team/254/2024"], after: [] }) } },
];

// The team page's first reads from the Teams page, which has read the index: each may have
// been sent by the intent read during the dwell, before the timer (so each is optional).
const TEAM_FROM_TEAMS = ["?live/team_years/2027.part=0", "?part:0", "?v:team/254", "?live/event/2027aaa", "?v:event/2027bbb", "?manifest"];
const DWELL_MS = 150;

// Moves: `from` loaded cold, then `step`. Step kinds: "route" (the page's router to `to`, as
// a click on a link does), "link" (the pointer rests DWELL_MS on the link, then clicks it),
// "year" (the team page's season menu), "team" (Compare's team menu).
const CONTAINED_MOVES = [
  { id: "ev-ev", from: "/event/2027aaa", fromPred: CONTAINED_PRED.event, step: { kind: "route", to: "/event/2027bbb" }, pred: CONTAINED_PRED.event,
    expect: { earlier: { before: ["live/event/2027bbb 404", "v:event/2027bbb"], after: [] }, added: { before: ["?" + SF.live, "?v:season_figures/2027"], after: [] } } },
  { id: "ev-match", from: "/event/2027aaa", fromPred: CONTAINED_PRED.event, step: { kind: "route", to: "/match/2027aaa_qm1" }, pred: CONTAINED_PRED.match, expect: same(none) },
  { id: "match-ev", from: "/match/2027aaa_qm1", fromPred: CONTAINED_PRED.match, step: { kind: "route", to: "/event/2027aaa" }, pred: CONTAINED_PRED.event, expect: same(none) },
  { id: "team-ev", from: "/team/254", fromPred: CONTAINED_PRED.team, step: { kind: "route", to: "/event/2027bbb" }, pred: CONTAINED_PRED.event,
    expect: { earlier: none, added: { before: ["?" + SF.live, "?v:season_figures/2027"], after: [] } } },
  // From a page that loads none of the event file readers to a team page, by a link the
  // visitor rests on (DWELL_MS) and then clicks: the intent read toward the team page loads
  // its readers' chunk first (api/intentPageReads.ts), where the earlier build read at once.
  // Timed from the click; the intent read's requests during the dwell are before the timer.
  { id: "teams-team", from: "/teams", fromPred: CONTAINED_PRED.teams, step: { kind: "link", sel: 'a[href="/team/254/2027"]', to: "/team/254/2027" }, pred: CONTAINED_PRED.team,
    expect: { earlier: { before: TEAM_FROM_TEAMS, after: [] }, added: { before: ["?" + SF.live, "?v:season_figures/2027"], after: ["?" + SF.live, "?v:season_figures/2027", SF.part0] } } },
  { id: "team-summary", from: "/team/254", fromPred: CONTAINED_PRED.team, step: { kind: "year", label: "Summary" }, pred: CONTAINED_PRED.summary, expect: same(none) },
  // The index is in hand before the choice (Compare read teams/all through it; the Teams page
  // read it for the full season).
  { id: "teams-compare", from: "/teams", fromPred: CONTAINED_PRED.teams, via: "/compare#all-time", viaPred: CONTAINED_PRED.compareTab, step: { kind: "team", team: "254" }, pred: CONTAINED_PRED.compareChart,
    expect: { earlier: { before: ["part:0", "v:team/254"], after: [] }, added: { before: [SF.part0], after: [] } } },
  // Compare cold: a new context opens Compare's All Time tab, then team 254 is chosen.
  { id: "compare", from: "/compare#all-time", fromPred: CONTAINED_PRED.compareTab, step: { kind: "team", team: "254" }, pred: CONTAINED_PRED.compareChart,
    expect: { earlier: { before: ["part:0", "v:team/254"], after: [] }, added: { before: [SF.part0], after: [] } } },
  // Compare warm: the same, then a reload with the clock 61 s on and team 254 chosen again;
  // the stored copies are drawn (the cell times the second choice).
  { id: "compare-warm", from: "/compare#all-time", fromPred: CONTAINED_PRED.compareTab, step: { kind: "team", team: "254" }, pred: CONTAINED_PRED.compareChart, warm: true,
    expect: same(none) },
];

// The open case: the season figures file's answer held 150 ms behind the event file's (an
// edge miss on it alone), on the unsettled event's cold load.
const OPEN_CASE = { scenario: "event-live", mode: "cold", key: "live/season_figures/2027.bin", waitMs: 150 };

// A browser that visited before ship 2: the earlier build loads the scenario cold over the
// `embedded` files (as every file is at ship 2), storing event files and no season figures
// file; then the build measured opens it past the minute over the same files, in a new tab
// with the browser's cache emptied, so each build fetches and compiles its own code as after
// a deploy (the cell times that load). The new build draws the stored event file from its own fields with no
// request, as the earlier build does; the event file's background check reads the index.
const STORED_BEFORE = {
  id: "stored-before",
  scenario: "event-settled",
  mode: "after",
  expect: { earlier: { before: [], after: ["?manifest"] }, added: { before: [], after: [] } },
};

const PROFILES = {
  direct: null,
  broadband: { latency: 40, down: 50e6, up: 10e6, cpu: 1 },
  phone: { latency: 150, down: 9e6, up: 2e6, cpu: 4 },
};

module.exports = { SCENARIOS, ACTIONS, INSITE, PROFILES, PRED, CONTAINED, CONTAINED_MOVES, OPEN_CASE, STORED_BEFORE, DWELL_MS };
