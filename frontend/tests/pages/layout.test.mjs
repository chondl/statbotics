// Layout at the narrow end of the computer layout: what a visitor sees only once the real
// export's styles are applied by a real browser (widths, wrapping, font sizes and the
// moment the data arrives), which no test of the components' code can measure.
import assert from "node:assert/strict";
import { test } from "node:test";
import { deflateSync, inflateSync } from "node:zlib";

import { T0 } from "./makeFixtures.mjs";
import { DATA_ORIGIN, suite } from "./suite.mjs";

const S = await suite();
const ACTION_LIMIT_MS = 10000;
const at = (width) => ({ context: { viewport: { width, height: 900 } } });

async function until(cond, what) {
  const end = Date.now() + ACTION_LIMIT_MS;
  while (Date.now() < end) {
    if (await cond()) return;
    await new Promise((r) => setTimeout(r, 50));
  }
  assert.fail(`${what} did not happen within ${ACTION_LIMIT_MS} ms`);
}

// Answers the page's requests for an R2 key matching `match` with the fake's object as
// `change` rewrites it: the state a case needs, built here without touching the fixtures.
async function rewrite(pg, match, change) {
  await pg.page.route(
    (url) => url.href.startsWith(DATA_ORIGIN + "/") && match.test(url.pathname),
    async (route) => {
      const res = await route.fetch();
      if (res.status() !== 200) return route.fulfill({ response: res });
      const data = JSON.parse(inflateSync(await res.body()));
      change(data);
      return route.fulfill({ response: res, body: deflateSync(Buffer.from(JSON.stringify(data))) });
    }
  );
}

// Leftover 5.5. Four-digit scores happen (1265 to 1262 at a 2026 offseason event), and
// team numbers above 9999 now exist. The 2027 event in the fixtures gets a qualification
// match won 1265 to 1262 with every ranking point, predicted the same way, and team 254's
// first playoff match an opposing alliance of three five-digit teams that won.
function bigNumbers(ev) {
  const q = ev.matches.find((m) => !m.elim && m.status === "Completed");
  Object.assign(q.result, { winner: "red", red_score: 1265, blue_score: 1262 });
  Object.assign(q.result, { red_rp_1: 1, red_rp_2: 1, red_rp_3: 1 });
  Object.assign(q.pred, { winner: "red", red_score: 1265.4, blue_score: 1262.2 });
  Object.assign(q.pred, { red_rp_1: 0.9, red_rp_2: 0.9, red_rp_3: 0.9 });
  const p = ev.matches.find((m) => m.elim && m.alliances.red.team_keys.includes(254));
  p.alliances.blue.team_keys = [10888, 10988, 10808];
  p.result.winner = "blue";
}

// In the computer table: every score that leaves its cell's content box, and every pair
// of neighbours in an alliance cell (the chip and the team numbers, by their drawn text)
// less than 2 px apart.
const crowding = () => {
  const tables = [...document.querySelectorAll("div.border-2")].filter(
    (d) => getComputedStyle(d).display === "flex" && d.querySelector('a[href^="/match/"]')
  );
  const text = (el) => {
    const r = document.createRange();
    r.selectNodeContents(el);
    return r.getBoundingClientRect();
  };
  const found = [];
  if (!tables.length) found.push("no match table drawn");
  const width = Math.min(...tables.map((t) => t.getBoundingClientRect().width));
  for (const table of tables) {
    for (const cell of table.querySelectorAll('div[style*="tabular-nums"]')) {
      const c = cell.getBoundingClientRect();
      const left = c.left + parseFloat(getComputedStyle(cell).borderLeftWidth);
      const n = text(cell.firstElementChild);
      if (n.left < left - 0.5 || n.right > c.right + 0.5)
        found.push(
          `score ${cell.textContent} at ${n.left.toFixed(1)} in a cell from ${left.toFixed(1)}`
        );
    }
    for (const side of table.querySelectorAll("div")) {
      const items = [...side.children].filter((e) => e.matches('a[href^="/team/"], span[title]'));
      if (items.length < 2) continue;
      const rects = items.map((e) => (e.tagName === "A" ? text(e) : e.getBoundingClientRect()));
      for (let i = 1; i < rects.length; i++) {
        const gap = rects[i].left - rects[i - 1].right;
        if (gap < 2)
          found.push(
            `${items[i - 1].textContent} and ${items[i].textContent} ${gap.toFixed(1)} px apart`
          );
      }
    }
  }
  return { width, found };
};

test("match tables: a four-digit score stays in its cell and five-digit team numbers do not touch, from the table's narrowest", async () => {
  // The team page's table, with its EPA change column, is at its narrowest (800 px) from
  // an 800 px window to past 1100 px; the event page's is 800 px in an 800 px window.
  // [address, window width, tab to open, numbers the case must show]
  const cases = [
    ["/team/254", 800, null, ["1265", "10888"]],
    ["/team/254", 1024, null, ["1265", "10888"]],
    ["/team/254", 1280, null, ["1265", "10888"]],
    ["/team/254", 1600, null, ["1265", "10888"]],
    ["/event/2027aaa", 800, "Qual Matches", ["1265"]],
    ["/event/2027aaa", 800, "Playoff Matches", ["10888"]],
  ];
  const problems = [];
  S.data.use("A");
  for (const [path, width, tab, numbers] of cases) {
    const pg = await S.open(at(width));
    const where = `${path}${tab ? ` ${tab}` : ""} at ${width} px`;
    try {
      await rewrite(pg, /\/event\/2027aaa(\.|$)/, bigNumbers);
      await pg.load(path, { clock: T0 });
      if (tab) {
        await pg.page.locator("button[data-tab]", { hasText: tab }).first().click();
        await until(
          () => pg.page.evaluate((n) => document.body.innerText.includes(n), numbers[0]),
          `${where}: the tab drawn`
        );
      }
      const { width: tableWidth, found } = await pg.page.evaluate(crowding);
      const shown = await pg.page.evaluate(() => document.body.innerText);
      for (const n of numbers) if (!shown.includes(n)) found.push(`${n} is not on the page`);
      for (const f of found) problems.push(`${where} (table ${tableWidth} px): ${f}`);
    } finally {
      await pg.close();
    }
  }
  assert.deepEqual(problems, []);
});

// Leftover 5.6. Team 254 has played in 2027; its 2024 season is given no match, and its
// file is held while the visitor moves to 2024 with the season menu. Where the content
// starts must not change when the file arrives. On a first visit the page draws nothing
// below the title until its data is in, so only a move between seasons shows the row.
// Todo until the tab row keeps its height when a lone tab hides it
// (frontend/src/pagesContent/shared/tabs.tsx, the row's className): the row is drawn
// while loading and taken out when the data shows a single tab.
const ROW_KEEPS_ITS_HEIGHT = {
  todo: "shared/tabs.tsx: a row hidden for a lone tab keeps its height (invisible, not hidden)",
};
test(
  "team page: nothing moves when the data of a season without matches arrives",
  ROW_KEEPS_ITS_HEIGHT,
  async () => {
    S.data.use("A");
    const key = `${S.fx.keyOf("A", "team/254/2024")}.bin`;
    const pg = await S.open(at(800));
    try {
      await rewrite(pg, /\/team\/254\/2024\.bin$/, (data) => {
        data.matches = [];
        data.team_matches = [];
      });
      await pg.load("/team/254", { clock: T0 });
      const contentTop = () =>
        pg.page.evaluate(() => {
          const root = document.querySelector("button[data-tab]").closest(".flex-col.min-w-0");
          return root.lastElementChild.getBoundingClientRect().top + window.scrollY;
        });
      const loading = pg.page.getByText("Loading data, please wait...");
      const release = S.data.hold(key);
      const asked = S.data.received((p) => p === key, ACTION_LIMIT_MS);
      await pg.page.locator("#react-select-year-select-input").fill("2024");
      await pg.page.keyboard.press("Enter");
      await asked;
      await until(() => loading.isVisible(), "the loading line shown");
      const whileLoading = await contentTop();
      release();
      await until(async () => !(await loading.isVisible()), "the 2024 season drawn");
      assert.equal(await contentTop(), whileLoading, "the content moved when the data arrived");
    } finally {
      await pg.close();
    }
  }
);

// Leftover 5.8. A week's line of event types is one line at every width; the longest in
// the fixtures is "13 district, 9 regional, 3 district championships".
test("home page: each week's line of event types stays on one line", async () => {
  const wrapped = [];
  S.data.use("A");
  for (const width of [390, 800, 1024, 1280, 1600]) {
    const pg = await S.open(at(width));
    try {
      await pg.load("/", { clock: T0 });
      const lines = await pg.page.evaluate(() =>
        [...document.querySelectorAll('a[href*="&week="] span.block')].map((s) => {
          const r = document.createRange();
          r.selectNodeContents(s);
          const tops = new Set([...r.getClientRects()].map((x) => Math.round(x.top)));
          return { text: s.textContent, lines: tops.size, overflow: s.scrollWidth > s.clientWidth };
        })
      );
      assert.ok(lines.length >= 8, `${width} px: the week lines were not found`);
      for (const l of lines)
        if (l.lines !== 1 || l.overflow)
          wrapped.push(`${width} px: "${l.text}" ${l.lines} lines${l.overflow ? ", cut off" : ""}`);
    } finally {
      await pg.close();
    }
  }
  assert.deepEqual(wrapped, []);
});
