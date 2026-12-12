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

const PROFILES = {
  direct: null,
  broadband: { latency: 40, down: 50e6, up: 10e6, cpu: 1 },
  phone: { latency: 150, down: 9e6, up: 2e6, cpu: 4 },
};

module.exports = { SCENARIOS, ACTIONS, INSITE, PROFILES, PRED };
