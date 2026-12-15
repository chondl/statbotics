// The first view: a page renders and loads only what its first view needs (the page-load
// plan's U3). Pure rules are tested directly; where a rule is about which code a file
// imports, the test reads the source text.
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

import { CSV_URL_KEPT_MS, csvFor, saveText } from "../src/components/Table/csv.ts";
import {
  DEFAULT_ROWS_PER_PAGE,
  EVENT_ROWS_PER_PAGE,
  TEAMS_ROWS_PER_PAGE,
} from "../src/components/Table/rowsPerPage.ts";
import { mountedTabs } from "../src/pagesContent/shared/tabsLogic.ts";
import { isDefaultTeamsView, teamsSource } from "../src/pagesContent/teams/teamsSource.ts";

const SRC = fileURLToPath(new URL("../src", import.meta.url));

function sourceFiles(dir) {
  const out = [];
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) out.push(...sourceFiles(p));
    else if (/\.(ts|tsx)$/.test(name)) out.push(p);
  }
  return out;
}

function code(text) {
  return text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");
}

const read = (rel) => code(readFileSync(join(SRC, rel), "utf8"));

// The body of the arrow function assigned to `name`, by matching braces.
function functionBody(text, name) {
  const start = text.indexOf(`const ${name} = `);
  if (start < 0) return null;
  const open = text.indexOf("{", start);
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "{") depth++;
    else if (text[i] === "}") {
      depth--;
      if (depth === 0) return { from: open, to: i };
    }
  }
  return null;
}

// --- Tabs -------------------------------------------------------------------------------

test("only the shown and already opened tabs mount", () => {
  assert.deepEqual(mountedTabs(4, 0, new Set()), [true, false, false, false]);
  assert.deepEqual(mountedTabs(4, 2, new Set()), [false, false, true, false]);
  // A tab once opened stays mounted (hidden) when another is chosen.
  assert.deepEqual(mountedTabs(4, 3, new Set([0, 2])), [true, false, true, true]);
  // An opened index beyond the tabs (the tabs changed) mounts nothing.
  assert.deepEqual(mountedTabs(2, 1, new Set([5])), [false, true]);
  assert.deepEqual(mountedTabs(0, 0, new Set()), []);
});

// Components used only by a tab that is not the first one load when the tab first mounts.
const LAZY_TABS = [
  ["pagesContent/teams/tabs.tsx", ["Figures/Bubble", "./figures", "./breakdownTable"]],
  [
    "pagesContent/event/[event_id]/tabs.tsx",
    ["Figures/Bubble", "./figures", "./simulation", "./sos", "./alliances", "./matches"],
  ],
  ["pagesContent/team/tabs.tsx", ["./figures"]],
  ["pagesContent/compare/tabs.tsx", ["./multiYear"]],
];

for (const [file, modules] of LAZY_TABS) {
  test(`${file}: later tabs' components load through next/dynamic`, () => {
    const text = read(file);
    for (const m of modules) {
      const esc = m.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");
      assert.doesNotMatch(
        text,
        new RegExp(`^import [^;]*from "[^"]*${esc}";`, "m"),
        `${m} is imported statically`
      );
      assert.match(text, new RegExp(`import\\("[^"]*${esc}"\\)`), `${m} has no dynamic import`);
    }
  });
}

test("no page file outside the chart components imports a chart library", () => {
  for (const p of sourceFiles(SRC)) {
    const rel = relative(SRC, p).split("\\").join("/");
    if (rel.startsWith("components/Figures/")) continue;
    assert.doesNotMatch(code(readFileSync(p, "utf8")), /from "(@nivo\/|highcharts)/, rel);
  }
});

// --- CSV --------------------------------------------------------------------------------

test("no table imports CSVLink; the CSV rows are built only by the download handler", () => {
  const tableDir = join(SRC, "components/Table");
  let handlers = 0;
  for (const p of sourceFiles(tableDir)) {
    const rel = relative(SRC, p);
    const text = code(readFileSync(p, "utf8"));
    assert.doesNotMatch(text, /CSVLink|react-csv/, `${rel} uses react-csv`);
    if (rel.endsWith("csv.ts")) continue;
    const calls = [...text.matchAll(/\bcsvFor\(/g)].map((m) => m.index);
    if (calls.length === 0) continue;
    const body = functionBody(text, "downloadCsv");
    assert.ok(body, `${rel} calls csvFor outside a downloadCsv handler`);
    for (const at of calls) {
      assert.ok(at > body.from && at < body.to, `${rel}: csvFor called outside downloadCsv`);
    }
    handlers++;
  }
  assert.ok(handlers >= 1, "no table builds a CSV");
});

test("csvFor: a header of the row fields, every cell quoted, # first when ranked", () => {
  const rows = [
    { num: 254, team: "The Cheesy Poofs", epa: 0 },
    { num: 6238, team: 'Say "hi"', epa: null },
  ];
  assert.equal(
    csvFor(rows),
    ['"num","team","epa"', '"254","The Cheesy Poofs","0"', '"6238","Say ""hi""",""'].join("\n")
  );
  const pos = new Map([
    [rows[0], 1],
    [rows[1], 1],
  ]);
  assert.equal(
    csvFor(rows, ["team", "num"], (r) => pos.get(r)),
    ['"#","team","num"', '"1","The Cheesy Poofs","254"', '"1","Say ""hi""","6238"'].join("\n")
  );
});

test("csvFor: a field missing from the first row still gets a column; no rows, no lines", () => {
  assert.equal(csvFor([{ a: 1 }, { a: 2, b: true }]), '"a","b"\n"1",""\n"2","true"');
  assert.equal(csvFor([]), "");
});

// --- The Teams page ---------------------------------------------------------------------

const view = (query, hash = "") => ({ query, hash });

test("the CSV's object address is revoked only after the download has started", () => {
  const log = [];
  const timers = [];
  const a = { click: () => log.push("click"), remove: () => log.push("remove") };
  saveText("x,y", "t.csv", {
    makeUrl: (blob) => (log.push(`url ${blob.text}`), "blob:1"),
    revokeUrl: (url) => log.push(`revoke ${url}`),
    makeLink: () => a,
    attach: () => log.push("attach"),
    later: (fn, ms) => timers.push([fn, ms]),
    makeBlob: (text) => ({ text }),
  });
  assert.equal(a.href, "blob:1");
  assert.equal(a.download, "t.csv");
  assert.deepEqual(log, ["url x,y", "attach", "click", "remove"]);
  assert.equal(timers.length, 1);
  assert.ok(timers[0][1] >= CSV_URL_KEPT_MS && CSV_URL_KEPT_MS >= 1000);
  timers[0][0]();
  assert.equal(log.at(-1), "revoke blob:1");
});

test("the default view draws the top 100 until an action needs the season", () => {
  assert.equal(teamsSource(view({}), null), "top");
  assert.equal(teamsSource(view({ year: "2024" }), null), "top");
  assert.equal(teamsSource(view({}, "#"), null), "top");
  // Opening the Insights tab, the one the top 100 draws, needs nothing more.
  assert.equal(teamsSource(view({}), { tab: "insights" }), "top");
  assert.equal(isDefaultTeamsView(view({ year: "2027" })), true);
});

test("a filter, sort, search or tab in the address draws from the full season", () => {
  assert.equal(teamsSource(view({ state: "CA" }), null), "full");
  assert.equal(teamsSource(view({ year: "2027", country: "USA" }), null), "full");
  assert.equal(teamsSource(view({ district: "" }), null), "full");
  assert.equal(teamsSource(view({ sort: "epa" }), null), "full");
  assert.equal(teamsSource(view({ search: "poofs" }), null), "full");
  assert.equal(teamsSource(view({}, "#bubble-chart"), null), "full");
  assert.equal(teamsSource(view({}, "#insights"), null), "full");
});

test("opening Breakdown, Bubble Chart or Figures needs the season", () => {
  for (const tab of ["breakdown", "bubble-chart", "figures"]) {
    assert.equal(teamsSource(view({}), { tab }), "full", tab);
  }
});

test("sort, search, filter, paging past 100 rows and CSV need the season", () => {
  for (const action of ["sort", "search", "filter", "page", "csv"]) {
    assert.equal(teamsSource(view({}), action), "full", action);
  }
});

test("the Teams page's two paged tables start at 50 rows; other tables keep theirs", () => {
  assert.equal(TEAMS_ROWS_PER_PAGE, 50);
  // The top-100 file holds whole pages, so the default view's first pages need no more.
  assert.equal(100 % TEAMS_ROWS_PER_PAGE, 0);
  assert.equal(DEFAULT_ROWS_PER_PAGE, 10);
  assert.equal(EVENT_ROWS_PER_PAGE, 50);
  for (const [file, table] of [
    ["pagesContent/teams/insightsTable.tsx", "InsightsTable"],
    ["pagesContent/teams/breakdownTable.tsx", "BreakdownTable"],
  ]) {
    const text = read(file);
    const at = text.indexOf(`<${table}`);
    assert.ok(at >= 0, `${file}: no ${table}`);
    // The element's props: up to its own closing "/>", alone on its line.
    const props = text.slice(at, text.indexOf("\n      />", at));
    assert.match(props, /rowsPerPage=\{TEAMS_ROWS_PER_PAGE\}/, `${file}: ${table}'s size`);
  }
});

test("the Teams and Events pages read data only once the address's query is known", () => {
  for (const file of ["pages/teams/index.tsx", "pages/events/index.tsx"]) {
    assert.match(read(file), /router\.isReady/, file);
  }
});

test("the header reads its lists only once search is used", () => {
  const text = read("pagesContent/navbar.tsx");
  const effects = [...text.matchAll(/useEffect\(\(\) => \{([\s\S]*?)\n {2}\}, \[([^\]]*)\]\);/g)];
  for (const [, body, deps] of effects) {
    if (/getAll(Teams|Events)/.test(body)) {
      assert.match(body, /if \(!searchUsed\) return;/, "a list is read before search is used");
      assert.match(deps, /searchUsed/);
    }
  }
  assert.match(text, /onFocus=/);
  assert.match(text, /onInputChange=/);
});
