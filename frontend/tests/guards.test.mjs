// Guards that keep pages off the mirror's server (contract 4.2): pages read only
// prepared files, and exactly two reads (a filtered match board of the Records page, the filtered
// Upcoming list of the Matches page) go to the server, from one module. Outside the mirror a page reaches only Sentry
// (from the page collector, src/api/errorReports.ts), The Blue Alliance (from the robot
// photo helper, src/utils.tsx), YouTube's embedded player (from the match page's video,
// src/pagesContent/match/[match_id]/video.tsx) and Cheesy Arena's schedule templates on GitHub
// (from the event page's worker, src/pagesContent/event/[event_id]/worker.ts) (requirements F13.6).
// Cloudflare's Web Analytics beacon, the fifth, is written into each page by Cloudflare as it
// serves it; no source names it, so no rule here covers it. The export's settings, the release in
// every page and the server exceptions' answers are checked here too.
//
// They are a fast check of the source text. Each rule names what may appear and in which
// files; a test runs every rule over the six ways the review of Fri 2026-12-11 broke the
// rule while the old guards passed. What a text check still cannot see: an address
// assembled at run time from parts that each look harmless and handed to an allowed
// reader or to a JSX attribute (`<img src={a + b}>`), a property name built from parts
// (`window["fe" + "tch"]`), and requests made inside a library. The check at the end of a
// ship (the browser's own request log, `make ship-check`) is the guard for those.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { noteworthyPath, readServerAnswer, upcomingPath } from "../src/api/core/serverQuery.ts";

const FRONTEND = fileURLToPath(new URL("..", import.meta.url));
const SRC = join(FRONTEND, "src");

function sourceFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...sourceFiles(p));
    else if (/\.(ts|tsx|js|jsx|mjs|cjs)$/.test(name)) out.push(p);
  }
  return out;
}

// Comments do not count: a `//` after a colon is part of an address and is kept.
function code(text) {
  return text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");
}

const files = sourceFiles(SRC).map((p) => ({
  rel: relative(SRC, p).split("\\").join("/"),
  text: code(readFileSync(p, "utf8")),
}));

const API_PAGES = ["pages/docs/api.tsx", "pages/docs/rest.tsx", "pages/docs/python.tsx"];

// Each rule: what it finds, and the only files where it may appear.
const RULES = [
  {
    name: "BACKEND_URL (the mirror's server)",
    re: /\bBACKEND_URL\b/,
    allowed: ["constants.tsx", "api/serverExceptions.ts", "pages/docs/api.tsx", "pages/docs/rest.tsx"],
  },
  {
    name: "PUBLIC_API_URL (the API's host)",
    re: /\bPUBLIC_API_URL\b/,
    allowed: ["constants.tsx", "pages/docs/api.tsx", "pages/docs/python.tsx"],
  },
  {
    name: "the API's host by name",
    re: /api[-.]statbotics/i,
    allowed: ["constants.tsx", "pages/docs/api.tsx", "pages/docs/python.tsx"],
  },
  {
    name: "the site API's path",
    re: /\/v3\/site\b/,
    allowed: ["constants.tsx", "pages/docs/rest.tsx"],
  },
  {
    name: "the mirror's domain, whole or in part",
    re: /popcornpenguins\./i,
    allowed: ["constants.tsx"],
  },
  {
    name: "Google's storage",
    re: /storage\.googleapis\.com/,
    allowed: [],
  },
  {
    name: "BUCKET_URL (the prepared files)",
    re: /\bBUCKET_URL\b/,
    allowed: ["constants.tsx", "api/storage.tsx"],
  },
  {
    name: "a request other than fetch",
    re: /\bXMLHttpRequest\b|\bsendBeacon\b|\bEventSource\b|\bWebSocket\b|\bimportScripts\b|\bnew\s+Image\s*\(|\.src\s*=(?!=)/,
    allowed: [],
  },
  {
    // `fetch` as a name, however it is reached: called, passed, aliased, or quoted.
    // Prose ("fetch them once") is not code.
    name: "fetch",
    re: /\bfetch\b(?!\s+[a-z])|["'`]fetch["'`]/,
    allowed: [
      "api/storage.tsx", // the prepared files
      "api/core/reader.ts", // the reader, handed fetch by storage.tsx
      "api/earlyReads.ts", // the head script's early reads: only the data address, from storage.tsx's BUCKET_URL
      "api/home.ts", // the site's own /cdn-cgi/trace and /data/colos.json
      "api/serverExceptions.ts", // the two exceptions
      "utils.tsx", // The Blue Alliance's team photos
      "pagesContent/event/[event_id]/worker.ts", // the simulation's schedules on GitHub
    ],
  },
  // The exception to the tenet (requirements F13.6): error reports go to Sentry, robot
  // photos come from The Blue Alliance, the match page's video plays in YouTube's player,
  // the event page's schedule templates come from Cheesy Arena on GitHub, each from one file.
  {
    name: "Sentry's address or library",
    re: /sentry\.io|@sentry\//i,
    allowed: ["api/errorReports.ts"],
  },
  {
    name: "The Blue Alliance's API address",
    re: /thebluealliance\.com\/api\b|\/api\/v3\/team\/frc/i,
    allowed: ["utils.tsx"],
  },
  {
    // The player itself; a link to a video's own page (youtube.com/watch) loads nothing.
    name: "YouTube's player",
    re: /youtube(-nocookie)?\.com\/embed\b|youtube\.com\/iframe_api|ytimg\.com/i,
    allowed: ["pagesContent/match/[match_id]/video.tsx"],
  },
  {
    // GitHub's file address; a link to a page of github.com (the SOS article's) reads nothing.
    name: "GitHub's schedule templates",
    re: /raw\.githubusercontent\.com/i,
    allowed: ["pagesContent/event/[event_id]/worker.ts"],
  },
];

function breaches(list) {
  const out = [];
  for (const f of list) {
    for (const r of RULES) {
      if (r.re.test(f.text) && !r.allowed.includes(f.rel)) out.push(`${f.rel}: ${r.name}`);
    }
  }
  return out;
}

test("no source file breaks a rule", () => {
  assert.deepEqual(breaches(files), []);
});

test("the guards catch the six ways the review broke the rule", () => {
  const samples = [
    {
      rel: "pagesContent/team/a.tsx",
      text: 'const x = new XMLHttpRequest(); x.open("GET", "https://api-statbotics.popcornpenguins.com/v3/team/254");',
    },
    { rel: "pagesContent/team/b.tsx", text: 'navigator.sendBeacon(PUBLIC_API_URL + "/ping");' },
    { rel: "pagesContent/team/c.tsx", text: '<img src={"https://api-statbotics.popcornpenguins.com/v3/team/254"} />' },
    { rel: "pagesContent/team/d.tsx", text: 'const get = window["fetch"]; get(PUBLIC_API_URL + "/team/254");' },
    { rel: "api/extra.ts", text: 'export const x = () => fetch("https://api-statbotics.popcornpenguins.com/v3/site/team/254");' },
    {
      rel: "pagesContent/team/f.tsx",
      text: 'const host = ["api", "statbotics"].join("-") + ".example"; new Image().src = `https://${host}/v3`;',
    },
  ].map((s) => ({ ...s, text: code(s.text) }));
  for (const s of samples) {
    assert.notDeepEqual(breaches([s]), [], `${s.rel} must be caught: ${s.text}`);
  }
  // And the other ways of reaching fetch.
  for (const text of ["const f = fetch;", "globalThis.fetch.call(null, u)", "const { fetch: g } = window;", "load(fetch)"]) {
    assert.notDeepEqual(breaches([{ rel: "pagesContent/x.tsx", text }]), [], text);
  }
  // Prose and comments are not code.
  assert.deepEqual(breaches([{ rel: "pagesContent/x.tsx", text: code("// uses fetch\n<p>fetch them once</p>") }]), []);
});

test("the server exceptions are exactly two", () => {
  const text = files.find((f) => f.rel === "api/serverExceptions.ts").text;
  const exports = text.match(/^\s*export\b.*$/gm) ?? [];
  assert.equal(exports.length, 2, exports.join("\n"));
  assert.match(text, /export async function getFilteredRecordMatches\(/);
  assert.match(text, /export async function getFilteredUpcomingMatches\(/);
  // Their paths come from the tested builder, which gives none without a filter.
  assert.match(text, /from "\.\/core\/serverQuery"/);
  assert.match(text, /if \(suffix === null\) return \{ status: "missing"/);
  // Their answers are read by the tested reader (D9).
  assert.match(text, /return readServerAnswer<T>\(fetch, `\$\{BACKEND_URL\}\$\{suffix\}`, suffix\);/);
});

test("with no filter set the exceptions have no server path: unfiltered reads go to the prepared files", () => {
  const none = { country: null, state: null, district: null, elim: null };
  assert.equal(noteworthyPath(2026, { ...none, week: null }), null);
  assert.equal(noteworthyPath(2026, { ...none, country: "", week: null }), null);
  assert.equal(upcomingPath({ ...none, minutes: null }, "predicted_time"), null);
  assert.equal(noteworthyPath(2026, { ...none, week: 3 }), "/noteworthy_matches/2026?week=3");
  assert.equal(
    noteworthyPath(2026, { ...none, state: "CA", elim: "true", week: null }),
    "/noteworthy_matches/2026?state=CA&elim=true"
  );
  assert.equal(
    upcomingPath({ ...none, country: "USA", minutes: "60" }, "max_epa"),
    "/upcoming_matches?limit=20&metric=max_epa&minutes=60&country=USA"
  );
  assert.equal(
    upcomingPath({ ...none, district: "a&b", minutes: null }, "sum_epa"),
    "/upcoming_matches?limit=20&metric=sum_epa&district=a%26b"
  );
});

test("the server failing on a filtered tab gives the status line with the answer's status", async () => {
  // D9: the filtered match boards and the filtered Upcoming list show the status line, never an
  // empty list, when the server cannot be reached, answers an error or answers unreadably.
  const answer = (status, json) => async () => ({ ok: status === 200, status, json });
  const path = "/noteworthy_matches/2026?week=3";
  const url = `https://api.example/v3/site${path}`;
  const offline = async () => {
    throw new TypeError("Failed to fetch");
  };
  assert.deepEqual(await readServerAnswer(offline, url, path), { status: "missing", path, httpStatus: null });
  assert.deepEqual(await readServerAnswer(answer(502, async () => ({})), url, path), {
    status: "missing",
    path,
    httpStatus: 502,
  });
  const unreadable = answer(200, async () => {
    throw new SyntaxError("Unexpected token <");
  });
  assert.deepEqual(await readServerAnswer(unreadable, url, path), { status: "missing", path, httpStatus: 200 });
  const asked = [];
  const good = async (u) => {
    asked.push(u);
    return { ok: true, status: 200, json: async () => [{ key: "2026casj_qm1" }] };
  };
  assert.deepEqual(await readServerAnswer(good, url, path), { status: "ok", data: [{ key: "2026casj_qm1" }] });
  assert.deepEqual(asked, [url]);
});

test("the storage module has no query() and no fallback flag", () => {
  const text = files.find((f) => f.rel === "api/storage.tsx").text;
  assert.doesNotMatch(text, /\bquery\b|checkBucket|BACKEND_URL/);
});

test("only `errorReports.ts` names Sentry's address; only `utils.tsx` names The Blue Alliance's; only the match page's video names YouTube's player; only the event page's worker names GitHub's file address", () => {
  const rule = (name) => RULES.filter((r) => r.name === name);
  const sentry = rule("Sentry's address or library");
  const tba = rule("The Blue Alliance's API address");
  const player = rule("YouTube's player");
  const schedules = rule("GitHub's schedule templates");
  assert.equal(sentry.length + tba.length + player.length + schedules.length, 4);
  const VIDEO = "pagesContent/match/[match_id]/video.tsx";
  const WORKER = "pagesContent/event/[event_id]/worker.ts";
  for (const f of files) {
    assert.equal(sentry[0].re.test(f.text), f.rel === "api/errorReports.ts", `${f.rel}: Sentry`);
    assert.equal(tba[0].re.test(f.text), f.rel === "utils.tsx", `${f.rel}: The Blue Alliance's API`);
    assert.equal(player[0].re.test(f.text), f.rel === VIDEO, `${f.rel}: YouTube's player`);
    assert.equal(schedules[0].re.test(f.text), f.rel === WORKER, `${f.rel}: GitHub's schedule templates`);
  }
  assert.notDeepEqual(
    breaches([{ rel: "components/x.tsx", text: 'fetch(`https://raw.githubusercontent.com/Team254/cheesy-arena/main/schedules/${n}.csv`)' }]),
    []
  );
  // A link to a page of github.com is not a read.
  assert.deepEqual(
    breaches([{ rel: "components/x.tsx", text: '<a href="https://github.com/Team254/cheesy-arena/tree/main/schedules">' }]),
    []
  );
  assert.notDeepEqual(
    breaches([{ rel: "components/x.tsx", text: '<iframe src={`https://www.youtube.com/embed/${id}`} />' }]),
    []
  );
  // A link to a video's own page is not the player.
  assert.deepEqual(
    breaches([{ rel: "components/x.tsx", text: 'const u = `https://www.youtube.com/watch?v=${id}`;' }]),
    []
  );
  for (const text of [
    'import * as S from "@sentry/browser";',
    'fetch("https://o1.ingest.us.sentry.io/api/7/envelope/")',
  ]) {
    assert.notDeepEqual(breaches([{ rel: "components/x.tsx", text }]), [], text);
  }
  assert.notDeepEqual(
    breaches([{ rel: "components/x.tsx", text: 'get("https://www.thebluealliance.com/api/v3/team/frc254/media/2026")' }]),
    []
  );
  // A link to a page of The Blue Alliance is not a read.
  assert.deepEqual(
    breaches([{ rel: "components/x.tsx", text: '<a href="https://www.thebluealliance.com/event/2026casj">' }]),
    []
  );
});

const SIX = ["PROD", "BACKEND_URL", "BUCKET_URL", "RELEASE_COMMIT", "SENTRY_DSN", "SENTRY_REPORT_SHARE"];
const GOOD = {
  PROD: "True",
  BACKEND_URL: "https://api.example/v3/site",
  BUCKET_URL: "https://data.example",
  RELEASE_COMMIT: "0123456789abcdef0123456789abcdef01234567",
  SENTRY_DSN: "https://key@o1.ingest.example/7",
  SENTRY_REPORT_SHARE: "0.25",
};

// next.config.js loaded as the export loads it (NODE_ENV=production), in its own process.
function loadConfig(settings) {
  const env = { PATH: process.env.PATH, NODE_ENV: "production", ...settings };
  const r = spawnSync(
    process.execPath,
    ["-e", 'process.stdout.write(JSON.stringify(require("./next.config.js").env))'],
    { cwd: FRONTEND, env, encoding: "utf8" }
  );
  return { status: r.status, out: r.stdout, err: r.stderr };
}

test("the export refuses to build without its six settings; `constants.tsx` has no production default", () => {
  const none = loadConfig({});
  assert.notEqual(none.status, 0);
  for (const name of SIX) assert.match(none.err, new RegExp(`missing setting: ${name}\\b`), name);
  for (const name of SIX) {
    const { [name]: _, ...rest } = GOOD;
    const r = loadConfig({ ...rest, [name]: "" });
    assert.notEqual(r.status, 0, `${name} empty`);
    assert.match(r.err, new RegExp(`missing setting: ${name}\\b`));
    assert.doesNotMatch(r.err, new RegExp(`missing setting: (?!${name}\\b)`), `only ${name} named`);
  }
  for (const [name, bad] of [
    ["PROD", "true"],
    ["RELEASE_COMMIT", "0123456789ab"],
    ["SENTRY_REPORT_SHARE", "1.5"],
    ["SENTRY_REPORT_SHARE", "all"],
  ]) {
    const r = loadConfig({ ...GOOD, [name]: bad });
    assert.notEqual(r.status, 0, `${name}=${bad}`);
    assert.match(r.err, new RegExp(`invalid setting: ${name}\\b`), `${name}=${bad}`);
  }
  const ok = loadConfig(GOOD);
  assert.equal(ok.status, 0, ok.err);
  assert.deepEqual(JSON.parse(ok.out), GOOD);

  const constants = files.find((f) => f.rel === "constants.tsx").text;
  assert.doesNotMatch(constants, /process\.env\.\w+\s*(\|\||\?\?|\?)/, "a setting read with a default");
  for (const name of SIX.filter((n) => n !== "SENTRY_REPORT_SHARE" && n !== "PROD")) {
    assert.match(constants, new RegExp(`export const ${name} = process\\.env\\.${name};`), name);
  }
  assert.match(constants, /export const PROD = process\.env\.PROD === "True";/);
  assert.match(constants, /export const SENTRY_REPORT_SHARE = Number\(process\.env\.SENTRY_REPORT_SHARE\);/);
});

test("every page's footer carries the commit", () => {
  const app = files.find((f) => f.rel === "pages/_app.tsx").text;
  const footer = /<footer[\s\S]*?<\/footer>/.exec(app)?.[0] ?? "";
  assert.match(
    footer,
    /<span className="text-xs">Release \{RELEASE_COMMIT\.slice\(0, 12\)\}<\/span>\s*<\/div>\s*<\/footer>$/,
    "the footer ends with the release"
  );
  const doc = files.find((f) => f.rel === "pages/_document.tsx").text;
  assert.match(doc, /<meta name="statbotics-release" content=\{RELEASE_COMMIT\} \/>/);
});

test("the API page reads no data", () => {
  const text = files.find((f) => f.rel === "pages/docs/api.tsx").text;
  assert.doesNotMatch(text, /\bfetch\(|from "\.\.\/\.\.\/api\//);
  assert.ok(!files.some((f) => f.rel === "pages/apikey.tsx"), "/apikey is a redirect, not a page");
});

// A page ships after every file it reads exists (the root CLAUDE.md, "Prepared files change
// only by adding"). The declared list's `until_marker` says the ship's check does not yet
// require a family (`pages-precondition` passes without the fill's marker): so while an entry
// carries it, no code under src names that family's path to read it. A build whose pages
// read the family cannot pass the ship's check having required nothing: its declared list
// must drop `until_marker` first, and then the check requires every file. The path grammar
// (yearFromPath.ts, held to the shared vectors) and the type declarations read nothing.
test("no page reads a family the declared list still marks until_marker", () => {
  const declared = JSON.parse(readFileSync(join(FRONTEND, "../backend/tests/data/prepared_files.json"), "utf8"));
  const family = (path) => path.slice(0, path.indexOf("/") + 1);
  const readers = files.filter((f) => !f.rel.startsWith("types/") && f.rel !== "api/yearFromPath.ts");
  const named = (fam) => readers.filter((f) => new RegExp(`[\`"']${fam}`).test(f.text)).map((f) => f.rel).sort();
  const gated = declared.files.filter((e) => e.until_marker !== undefined);
  for (const e of gated) {
    assert.deepEqual(named(family(e.path)), [], `${e.path} carries until_marker, and these files read it`);
  }
  // The rule sees what it must: the event pages' paths are named the same way.
  assert.ok(named("event/").length > 0);
});

// The season-file design's old fields (an event file's `year` and its team events'
// `epa.norm`; team/{n}'s `team.norm_epa`) leave live seasons' files at ship 3, 7 days after
// ship 2. From ship 2 an event page draws them only from a file that carries them (written
// with them embedded) and joins every other file with its season figures file, so the
// pages read an event file of either shape and nothing else of the old fields.
test("no page reads an old field but from a file that carries them: other event data reaches pages joined with its season figures file", () => {
  const where = (re) => files.filter((f) => re.test(f.text)).map((f) => f.rel).sort();
  // An event file is read by the event and match pages' function, which joins it, and by
  // the current-season team page, which takes neither old field from it.
  assert.deepEqual(where(/\bpaths\.event\(/), [
    "api/core/pageReads.ts",
    "api/core/seasonFigures.ts",
    "api/core/teamYear.ts",
  ]);
  const eventReads = files.find((f) => f.rel === "api/core/seasonFigures.ts").text;
  assert.match(
    eventReads,
    /export async function readEventFile[\s\S]*?if \(e\.status === "ok" && carriesSeasonFigures\(e\.data\)\) return e;\s*const f = await figures;\s*if \(e\.status !== "ok" \|\| f\.status !== "ok" \|\| matching\(key, e, f\)\) return joinSeasonFigures\(e, f\);\s*return rejoined\(key, e, rejoin\);/
  );
  // Choice 3: a pair read again is joined only when it matches; otherwise the status line.
  assert.match(eventReads, /const apart = [^;]*!matching\(key, event, figures\);[\s\S]*?apart\s*\?\s*\{ status: "missing"/);
  const teamYear = files.find((f) => f.rel === "api/core/teamYear.ts").text;
  assert.doesNotMatch(teamYear, /\.norm\b|event\.year\b|\bevents?\[[^\]]*\]\.year\b/);
  // Every event page and match page reads through getEvent, whose data is readEventFile's;
  // an intent read toward one is given it (pageReads.ts's readPageFirst, from
  // intentPageReads.ts).
  assert.deepEqual(where(/\breadEventFile!?\(/), [
    "api/core/pageReads.ts",
    "api/core/seasonFigures.ts",
    "api/event.tsx",
    "api/intentPageReads.ts",
  ]);
  assert.deepEqual(where(/\bgetEvent\(/).filter((f) => f.startsWith("api/")), ["api/event.tsx", "api/match.tsx"]);
  // team.norm_epa: read by no page.
  assert.deepEqual(where(/\bteam\??\.norm_epa\b/), []);
});

// The store reads an event file only once its companion reads are installed
// (installSeasonFigures, api/seasonFiguresReads.ts); a read before that throws outside the
// read's own catch, and the page would stay on "Loading" with no status line. So the
// freshness that marks an event file (and its season figures file's) is named only by the
// import-free readers of event files in core/, and outside core/ those readers are called
// only by entry points that install first, in the same function, before the call.
const EVENT_FILE_READERS = /\b(readEventFile|readTeamPage|readCurrentTeamYear|readPageFirst)!?\(/g;
// A header destination reads no event file (readPageFirst reads its pageFiles).
const READS_NO_EVENT_FILE = ["if (isHeader(destination)) return readPageFirst(destination, deps);"];

// The calls of an event file's reader, outside core/, with no install before them in their
// function (the text from the function's start: the last top-level declaration before).
function readsWithoutInstall(file) {
  const out = [];
  for (const m of file.text.matchAll(EVENT_FILE_READERS)) {
    if (/^\s*(export\s+)?(async\s+)?function\s+$/.test(file.text.slice(Math.max(0, m.index - 30), m.index).split("\n").pop())) continue;
    const lineStart = file.text.lastIndexOf("\n", m.index) + 1;
    const line = file.text.slice(lineStart, file.text.indexOf("\n", m.index)).trim();
    if (READS_NO_EVENT_FILE.includes(line)) continue;
    const before = file.text.slice(0, m.index);
    const fnStart = Math.max(before.lastIndexOf("\nexport "), before.lastIndexOf("\nfunction "), before.lastIndexOf("\nasync function "));
    if (!/\binstallSeasonFigures\(\)/.test(before.slice(fnStart))) out.push(`${file.rel}: ${line}`);
  }
  return out;
}

test("every read of an event file goes through an entry point that installs the store's companion reads first", () => {
  const where = (re) => files.filter((f) => re.test(f.text)).map((f) => f.rel).sort();
  assert.deepEqual(where(/\b(eventFreshness|seasonFiguresFreshness)\b/), [
    "api/core/seasonFigures.ts",
    "api/core/seasonFiguresReads.ts",
    "api/core/store.ts",
    "api/core/teamYear.ts",
  ]);
  const outside = files.filter((f) => !f.rel.startsWith("api/core/") && new RegExp(EVENT_FILE_READERS.source).test(f.text));
  assert.deepEqual(outside.map((f) => f.rel).sort(), ["api/event.tsx", "api/intentPageReads.ts", "api/storage.tsx", "api/team.tsx"]);
  assert.deepEqual(outside.flatMap(readsWithoutInstall), []);
  // The rule sees what it must: a new fetcher reading an event file with no install.
  const breach = {
    rel: "api/newPage.tsx",
    text: code(`import { readEventFile } from "./core/seasonFigures";\nexport async function getThing(key: string) {\n  // installSeasonFigures() is not called here\n  return readEventFile(key, readFreshOrSettled);\n}\n`),
  };
  assert.deepEqual(readsWithoutInstall(breach), ["api/newPage.tsx: return readEventFile(key, readFreshOrSettled);"]);
  // An install in another function does not count.
  const elsewhere = { rel: "api/x.tsx", text: "export function a() {\n  installSeasonFigures();\n}\nexport function b() {\n  return readTeamPage(1, 2027, deps);\n}\n" };
  assert.equal(readsWithoutInstall(elsewhere).length, 1);
});
