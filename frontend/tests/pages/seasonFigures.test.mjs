// The event and match pages with the season figures file (the season-file design, "Pages";
// the details' table "Every entry path"). For each entry path: the requests the data address
// receives before content drawn and after it, which are the earlier build's plus the
// season figures file in the stage the design names; and over both values of
// SEASON_WIDE_FIELDS, files with the old fields (`embedded`, as every file is when ship 2
// ships) and without them (`left_out`), the page draws the same values. Only the real export,
// head script, store and browser cache together show the stages, the head script's early
// read being taken, and what the page draws.
import assert from "node:assert/strict";
import { test } from "node:test";

import { SEASON_WIDE_VALUES, T0, T_CLOSED, stateName } from "./makeFixtures.mjs";
import { DATA_ORIGIN, SITE_ORIGIN, listed, suite } from "./suite.mjs";

const S = await suite();
// A failure bound only: a passing test never waits it out.
const LIMIT_MS = 20000;
const SF = "live/season_figures/2027";

async function lastText(pg) {
  return (await pg.probe()).texts.at(-1).text;
}

// Each path: its address, state and clock; the requests before content drawn on a cold
// load, a reload inside the minute and a reload after it, and after content drawn on that
// last load. `was`: the earlier build's cold list, written from the details' table, to
// which the design adds only the season figures file.
function paths(value) {
  const st = (name) => stateName(name, value);
  const k = (path, name = "A") => S.fx.keyOf(st(name), path);
  return [
    {
      id: "unsettled event, live copy (hint absent, expired, current)",
      path: "/event/2027aaa",
      was: ["live/event/2027aaa", "manifest"],
      cold: ["live/event/2027aaa", SF, "manifest"],
      inside: [],
      warm: ["live/event/2027aaa", SF],
    },
    {
      id: "unsettled event's match",
      path: "/match/2027aaa_qm1",
      was: ["live/event/2027aaa", "manifest"],
      cold: ["live/event/2027aaa", SF, "manifest"],
      inside: [],
      warm: ["live/event/2027aaa", SF],
    },
    {
      // The probe: the season figures file's live copy at once (the first 200 taken). The
      // warm load draws the stored event file; one without the old fields draws the stored
      // season figures file with it and checks both after content drawn, one with them
      // (`embedded`) needs no season figures file and checks the event file alone.
      id: "settled event of a live season",
      path: "/event/2027bbb",
      was: ["live/event/2027bbb 404", "manifest", k("event/2027bbb")],
      cold: ["live/event/2027bbb 404", SF, "manifest", k("event/2027bbb")],
      inside: [],
      warm: [],
      warmAfter: value === "embedded" ? ["manifest"] : ["manifest", k("season_figures/2027")],
    },
    {
      id: "trailing season's unsettled event",
      path: "/event/2026ccc",
      was: ["live/event/2026ccc", "manifest"],
      cold: ["live/event/2026ccc", "live/season_figures/2026", "manifest"],
      inside: [],
      warm: ["live/event/2026ccc", "live/season_figures/2026"],
    },
    {
      id: "past season's event: both epoch files after the one index read",
      path: "/event/2024casj",
      was: ["manifest", k("event/2024casj")],
      cold: ["manifest", k("event/2024casj"), k("season_figures/2024")],
      inside: [],
      warm: [],
      warmAfter: ["manifest"],
    },
    {
      id: "past season's match",
      path: "/match/2024casj_qm1",
      was: ["manifest", k("event/2024casj")],
      cold: ["manifest", k("event/2024casj"), k("season_figures/2024")],
      inside: [],
      warm: [],
      warmAfter: ["manifest"],
    },
    {
      id: "trailing season after its close: past",
      path: "/event/2026ccc",
      state: "closed",
      clock: T_CLOSED,
      was: ["manifest", k("event/2026ccc", "closed")],
      cold: ["manifest", k("event/2026ccc", "closed"), k("season_figures/2026", "closed")],
      inside: [],
      warm: [],
      warmAfter: ["manifest"],
    },
  ];
}

const textsByPath = new Map();

for (const value of SEASON_WIDE_VALUES) {
  for (const sc of paths(value)) {
    test(`requests (${value}): ${sc.id}`, async () => {
      // The design adds the season figures file and nothing else.
      const added = sc.cold.filter((p) => !sc.was.includes(p));
      assert.ok(added.length === 1 && added[0].includes("season_figures/"), sc.id);
      S.data.use(stateName(sc.state ?? "A", value));
      const pg = await S.open();
      try {
        const t = sc.clock ?? T0;
        const cold = await pg.load(sc.path, { clock: t });
        assert.deepEqual(listed(cold.before), [...sc.cold].sort(), `${sc.id}: cold`);
        assert.deepEqual(listed(cold.after), [], `${sc.id}: cold, after content drawn`);
        assert.deepEqual(cold.dropped, [], `${sc.id}: cold, early reads not taken`);
        const text = await lastText(pg);
        const inside = await pg.load(sc.path, { clock: t + 30_000, how: "reload" });
        assert.deepEqual(listed(inside.before), [...sc.inside].sort(), `${sc.id}: inside the minute`);
        assert.deepEqual(listed(inside.after), [], `${sc.id}: inside the minute, after content drawn`);
        const warm = await pg.load(sc.path, { clock: await pg.later(61_000), how: "reload" });
        assert.deepEqual(listed(warm.before), [...sc.warm].sort(), `${sc.id}: after the minute`);
        assert.deepEqual(listed(warm.after), [...(sc.warmAfter ?? [])].sort(), `${sc.id}: after the minute, after content drawn`);
        assert.deepEqual(warm.dropped, [], `${sc.id}: after the minute, early reads not taken`);
        // Files with and without the old fields draw the same page.
        const key = `${sc.path} ${sc.state ?? "A"}`;
        if (textsByPath.has(key)) assert.equal(text, textsByPath.get(key), `${sc.id}: ${value} draws other values`);
        else textsByPath.set(key, text);
      } finally {
        await pg.close();
      }
    });
  }
}

// Clicks inside a visit: the event read decides, and the season figures file follows it,
// from memory or in the same stage.
for (const value of SEASON_WIDE_VALUES) {
  test(`clicks (${value}): event to event, event to match, match to event, team page to event`, async () => {
    const k = (path) => S.fx.keyOf(stateName("A", value), path);
    S.data.use(stateName("A", value));
    const pg = await S.open();
    try {
      await pg.load("/event/2027aaa", { clock: T0 });
      const toMatch = await pg.inSite("/match/2027aaa_qm1");
      assert.deepEqual(listed(toMatch.before), [], "event to match: from memory");
      const back = await pg.inSite("/event/2027aaa");
      assert.deepEqual(listed(back.before), [], "match to event: from memory");
      // Another event, nothing known of it: probed, its season figures file in the same stage.
      // The index is held from the first load, so each probe's versioned file is asked at
      // once, beside its live copy.
      const other = await pg.inSite("/event/2027bbb");
      assert.deepEqual(
        listed(other.before),
        ["live/event/2027bbb 404", SF, k("event/2027bbb"), k("season_figures/2027")].sort(),
        "event to event"
      );
      // The team page, then its event after the minute: the event at its live copy (the
      // season part dates it), the season figures file beside it.
      await pg.inSite("/team/254");
      await pg.setClock(await pg.later(61_000));
      const toEvent = await pg.inSite("/event/2027aaa");
      assert.deepEqual(listed(toEvent.before), ["live/event/2027aaa", SF].sort(), "team page to event");
    } finally {
      await pg.close();
    }
  });
}

// The season figures file is asked for while the event file's answer is still on its way:
// the same stage, never after it.
test("the season figures file is requested in the event file's stage, not after its answer", async () => {
  for (const [path, held, figures, state] of [
    ["/event/2027aaa", "live/event/2027aaa.bin", `${SF}.bin`, "A"],
    ["/event/2024casj", null, null, "A"],
  ]) {
    S.data.use(state);
    const pg = await S.open();
    const eventKey = held ?? `${S.fx.keyOf(state, "event/2024casj")}.bin`;
    const figuresKey = figures ?? `${S.fx.keyOf(state, "season_figures/2024")}.bin`;
    const release = S.data.hold(eventKey);
    try {
      const asked = S.data.received((p) => p === figuresKey, LIMIT_MS);
      const loaded = pg.load(path, { clock: T0 });
      try {
        await asked;
      } finally {
        release();
      }
      await loaded;
      const ev = S.data.log.findLast((e) => e.path === eventKey);
      const fig = S.data.log.findLast((e) => e.path === figuresKey);
      assert.ok(fig.seq < ev.answeredSeq, `${path}: the season figures file was asked after the event's answer`);
    } finally {
      release();
      await pg.close();
    }
  }
});

// Choice 1 (a): the page draws once, when both files are in hand. The open case: the event
// file answers and the season figures file's live copy is slow (an edge miss). It exists
// only for an event file without the old fields (`left_out`); one with them is drawn from
// its own fields as soon as it is in hand.
test("the open case: the page draws nothing until the season figures file arrives, then draws once", async () => {
  // With the old fields embedded: drawn while the season figures file is still held.
  S.data.use("A");
  const now = await S.open();
  const holdIt = S.data.hold(`${SF}.bin`);
  try {
    const asked = S.data.received((p) => p === `${SF}.bin`, LIMIT_MS);
    await now.setClock(T0);
    await now.page.goto(`${SITE_ORIGIN}/event/2027aaa`, { waitUntil: "commit" });
    await asked;
    await now.page.waitForFunction(() => /Marker A/.test(document.body.innerText), null, { timeout: LIMIT_MS });
  } finally {
    holdIt();
    await now.close();
  }
  S.data.use("A.left_out");
  const pg = await S.open();
  const release = S.data.hold(`${SF}.bin`);
  try {
    const asked = S.data.received((p) => p === `${SF}.bin`, LIMIT_MS);
    const loaded = pg.load("/event/2027aaa", { clock: T0 });
    await asked;
    // Whatever else has arrived, nothing is drawn while the season figures file is held.
    assert.equal((await pg.probe()).drawn, null, "drawn before the season figures file arrived");
    release();
    await loaded;
    const texts = (await pg.probe()).texts.map((t) => t.text);
    const withTable = texts.filter((t) => /Team Insights|Insights/.test(t) && /Marker A/.test(t));
    assert.equal(new Set(withTable).size, 1, "the page drew its content more than once");
  } finally {
    release();
    await pg.close();
  }
  // Held 150 ms, as an edge miss: the same, one draw.
  const slow = await S.open();
  try {
    S.data.waitMs(`${SF}.bin`, 150);
    const cold = await slow.load("/event/2027aaa", { clock: T0 });
    assert.ok(listed(cold.before).includes(SF));
    const texts = (await slow.probe()).texts.map((t) => t.text).filter((t) => /Marker A/.test(t));
    assert.equal(new Set(texts).size, 1, "the page drew its content more than once");
  } finally {
    await slow.close();
  }
});

// An event file without the old fields needs its season figures file: one that cannot be
// read is the status line naming it, never a fallback. An event file with them carries every
// value the page shows and is drawn from its own fields.
test("a missing season figures file is the status line naming it, reported with its path, for an event file without the old fields", async () => {
  S.data.use(stateName("A", "left_out"));
  const pg = await S.open();
  try {
    await pg.context.route(`${DATA_ORIGIN}/**/season_figures/**`, (route) =>
      route.fulfill({ status: 404, contentType: "text/html", body: "Not Found" })
    );
    const report = S.sentry.received((e) => e.tags?.subject === "season_figures/2027", LIMIT_MS, S.sentry.mark());
    await pg.setClock(T0);
    await pg.page.goto(`${SITE_ORIGIN}/event/2027aaa`, { waitUntil: "commit" });
    const { event } = await report;
    assert.equal(event.tags.kind, "status-line");
    assert.equal(event.tags.status, "404");
    const text = await pg.page
      .waitForFunction(() => (/Could not load this page's data/.test(document.body.innerText) ? document.body.innerText : null), null, {
        timeout: LIMIT_MS,
      })
      .then((h) => h.jsonValue());
    assert.ok(!/Marker A/.test(text), "the event was drawn without its season figures file");
  } finally {
    await pg.close();
  }
  S.data.use(stateName("A", "embedded"));
  const with404 = await S.open();
  try {
    await with404.context.route(`${DATA_ORIGIN}/**/season_figures/**`, (route) =>
      route.fulfill({ status: 404, contentType: "text/html", body: "Not Found" })
    );
    await with404.load("/event/2027aaa", { clock: T0 });
    const text = await lastText(with404);
    assert.match(text, /Marker A/);
    assert.doesNotMatch(text, /Could not load/);
  } finally {
    await with404.close();
  }
});

// A browser that visited before ship 2 holds stored event files written with the old fields
// and no season figures file. Emulated: a cold load stores both, then the stored season
// figures copy is deleted from the browser's store, as the earlier build never wrote one.
async function forgetStored(pg, path) {
  await pg.page.evaluate(
    (key) =>
      new Promise((resolve, reject) => {
        const open = indexedDB.open("keyval-store");
        open.onerror = () => reject(open.error);
        open.onsuccess = () => {
          const tx = open.result.transaction("keyval", "readwrite");
          tx.objectStore("keyval").delete(key);
          tx.oncomplete = () => {
            open.result.close();
            resolve();
          };
          tx.onerror = () => reject(tx.error);
        };
      }),
    `v7_${path}`
  );
}

test("a stored event file with the old fields and no stored season figures file draws with no request, past the minute", async () => {
  for (const [path, figures] of [
    ["/event/2027bbb", "season_figures/2027"],
    ["/event/2024casj", "season_figures/2024"],
  ]) {
    S.data.use(stateName("A", "embedded"));
    const pg = await S.open();
    try {
      await pg.load(path, { clock: T0 });
      const text = await lastText(pg);
      await forgetStored(pg, figures);
      const warm = await pg.load(path, { clock: await pg.later(61_000), how: "reload" });
      assert.deepEqual(listed(warm.before), [], `${path}: before content drawn`);
      // The event file's own check, and nothing of the season figures file.
      assert.deepEqual(listed(warm.after), ["manifest"], `${path}: after content drawn`);
      assert.equal(await lastText(pg), text, `${path}: other values`);
    } finally {
      await pg.close();
    }
  }
});

test("a stored event file without the old fields and no stored season figures file reads the season figures file", async () => {
  const k = (path) => S.fx.keyOf(stateName("A", "left_out"), path);
  S.data.use(stateName("A", "left_out"));
  const pg = await S.open();
  try {
    await pg.load("/event/2027bbb", { clock: T0 });
    const text = await lastText(pg);
    await forgetStored(pg, "season_figures/2027");
    const warm = await pg.load("/event/2027bbb", { clock: await pg.later(61_000), how: "reload" });
    assert.ok(listed(warm.before).includes(k("season_figures/2027")), listed(warm.before).join());
    assert.equal(await lastText(pg), text);
  } finally {
    await pg.close();
  }
});

// Choice 3 (decided Thu 2026-12-24): a page joins only matching files. The fake data address
// serves two publishes at once: version B, with one live copy still A's at the edge. The
// page reads the index once more at a fresh address and the current publish's files it
// names in one stage, draws B's values, never A's beside B's, and sends one note (a log
// line, no issue) with the wait. Only the real reader, store, head script and browser show
// the digest taken from the bytes, the requests in their stages and what is drawn.
test("a pair of two publishes is read once more through the index and drawn matching, with one note", async () => {
  for (const [name, reread, rereadPaths] of [
    ["figuresBehind", "season-figures", ["season_figures/2027"]],
    ["eventBehind", "both", ["event/2027aaa", "season_figures/2027"]],
  ]) {
    const state = stateName(name, "left_out");
    S.data.use(state);
    const pg = await S.open();
    try {
      const mark = S.sentry.mark();
      const cold = await pg.load("/event/2027aaa", { clock: T0 });
      assert.deepEqual(
        listed(cold.before),
        ["live/event/2027aaa", SF, "manifest", "manifest?fresh", ...rereadPaths.map((p) => S.fx.keyOf(state, p))].sort(),
        `${name}: the live copies, the index at a fresh address, the current publish's files`
      );
      const body = await pg.page.innerText("body");
      assert.match(body, /Marker B/, `${name}: the current publish is drawn`);
      assert.doesNotMatch(body, /Marker A|Could not load/, `${name}: the older publish or the status line drawn`);
      const { event } = await S.sentry.received((e) => e.tags?.kind === "season-figures-mismatch", LIMIT_MS, mark);
      assert.equal(event.type, "log");
      assert.equal(event.level, "warn");
      assert.equal(event.message, "Page read a matching season figures file again: event/2027aaa");
      assert.equal(event.tags.reread, reread);
      assert.equal(event.tags.outcome, "data");
      assert.equal(event.tags.read, "page");
      assert.equal(event.tags.mismatches, "1");
      assert.match(event.tags.waited_ms, /^\d+$/);
      // Inside the minute the matching pair is drawn from the store: no request.
      const inside = await pg.load("/event/2027aaa", { clock: T0 + 30_000, how: "reload" });
      assert.deepEqual(listed(inside.before), [], `${name}: inside the minute`);
      assert.match(await lastText(pg), /Marker B/);
    } finally {
      await pg.close();
    }
  }
  // Files with the old fields (written under `embedded`) are drawn from their own fields:
  // the same two publishes cost no read.
  S.data.use(stateName("figuresBehind", "embedded"));
  const embedded = await S.open();
  try {
    const cold = await embedded.load("/event/2027aaa", { clock: T0 });
    assert.deepEqual(listed(cold.before), ["live/event/2027aaa", SF, "manifest"].sort());
    assert.match(await lastText(embedded), /Marker B/);
  } finally {
    await embedded.close();
  }
});

test("offline, a stored event file with the old fields and no stored season figures file still draws", async () => {
  S.data.use(stateName("A", "embedded"));
  const pg = await S.open();
  try {
    await pg.load("/event/2027aaa", { clock: T0 });
    await forgetStored(pg, "season_figures/2027");
    // Past the event's minute, so the page asks the data address, which answers nothing.
    await pg.context.route(`${DATA_ORIGIN}/**`, (route) => route.abort("internetdisconnected"));
    await pg.setClock(await pg.later(61_000));
    await pg.page.reload({ waitUntil: "commit" });
    const text = await pg.page
      .waitForFunction(() => (/Marker A|Could not load/.test(document.body.innerText) ? document.body.innerText : null), null, {
        timeout: LIMIT_MS,
      })
      .then((h) => h.jsonValue());
    assert.match(text, /Marker A/);
    assert.doesNotMatch(text, /Could not load this page's data/);
  } finally {
    await pg.close();
  }
});

// Between the trailing close instant and the window close that retires the season, the index
// still names the trailing season (`trailing_year`) while the writers' live set, by the same
// clock rule as the pages' (`isLiveYearAt`, `desired_live_copies`), no longer holds its
// season figures file or its events: their live copies are gone. A trailing event's page then
// reads its event file and season figures file through the index's versioned keys and never
// asks for a live copy of the season, so the dropped copy reaches no page.
for (const value of SEASON_WIDE_VALUES) {
  test(`trailing season after its close instant, index not yet retired (${value}): through the index, no live copy`, async () => {
    const k = (path) => S.fx.keyOf(stateName("A", value), path);
    S.data.use(stateName("A", value));
    const pg = await S.open();
    const liveAsked = [];
    try {
      await pg.context.route(`${DATA_ORIGIN}/live/**/2026*`, (route) => {
        liveAsked.push(route.request().url());
        return route.fulfill({ status: 404, contentType: "text/html", body: "Not Found" });
      });
      const cold = await pg.load("/event/2026ccc", { clock: T_CLOSED });
      assert.deepEqual(listed(cold.before), ["manifest", k("event/2026ccc"), k("season_figures/2026")].sort());
      assert.deepEqual(listed(cold.after), []);
      assert.deepEqual(liveAsked, [], "a live copy of the trailing season was asked for");
      const text = await lastText(pg);
      assert.match(text, /Marker A/);
      assert.doesNotMatch(await pg.page.innerText("body"), /Could not load this page's data/);
    } finally {
      await pg.close();
    }
  });
}
