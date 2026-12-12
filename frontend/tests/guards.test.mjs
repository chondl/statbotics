// Guards that keep pages off the mirror's server (contract 4.2): pages read only
// prepared files, and exactly two reads (filtered Noteworthy, filtered Upcoming
// Matches) go to the server, from one module.
//
// They are a fast check of the source text. Each rule names what may appear and in which
// files; a test runs every rule over the six ways the review of Fri 2026-12-11 broke the
// rule while the old guards passed. What a text check still cannot see: an address
// assembled at run time from parts that each look harmless and handed to an allowed
// reader or to a JSX attribute (`<img src={a + b}>`), a property name built from parts
// (`window["fe" + "tch"]`), and requests made inside a library. The check at the end of a
// ship (the browser's own request log, `make ship-check`) is the guard for those.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { noteworthyPath, upcomingPath } from "../src/api/core/serverQuery.ts";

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
  assert.match(text, /export async function getFilteredNoteworthyMatches\(/);
  assert.match(text, /export async function getFilteredUpcomingMatches\(/);
  // Their paths come from the tested builder, which gives none without a filter.
  assert.match(text, /from "\.\/core\/serverQuery"/);
  assert.match(text, /if \(suffix === null\) return \{ status: "missing"/);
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

test("the storage module has no query() and no fallback flag", () => {
  const text = files.find((f) => f.rel === "api/storage.tsx").text;
  assert.doesNotMatch(text, /\bquery\b|checkBucket|BACKEND_URL/);
});

test("the API page reads no data", () => {
  const text = files.find((f) => f.rel === "pages/docs/api.tsx").text;
  assert.doesNotMatch(text, /\bfetch\(|from "\.\.\/\.\.\/api\//);
  assert.ok(!files.some((f) => f.rel === "pages/apikey.tsx"), "/apikey is a redirect, not a page");
});
