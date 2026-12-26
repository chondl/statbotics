// The season-file build's shared contract on the frontend's side
// (backend/tests/data/season_file_shapes.json): the TypeScript types in
// src/types/seasonFigures.ts name exactly the shapes' keys, the builders' recorded output
// and every fixture state of the page suite conform, the fixture states under `left_out`
// differ from `embedded` by exactly the old fields, and the fake data address's per-key wait.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { inflateSync } from "node:zlib";

import { SEASON_WIDE_VALUES, makeFixtures, stateName } from "./pages/makeFixtures.mjs";

const require = createRequire(import.meta.url);
const ts = require("typescript");

const SHAPES = JSON.parse(
  readFileSync(new URL("../../backend/tests/data/season_file_shapes.json", import.meta.url), "utf8")
);
const recorded = (name) =>
  JSON.parse(inflateSync(readFileSync(new URL(`./pages/fixtures/recorded/${name}.bin`, import.meta.url))));

// --- the check, the subset of JSON Schema the shapes use (as backend/tests/season_file_shapes.py) ---

const TYPES = {
  object: (v) => v !== null && typeof v === "object" && !Array.isArray(v),
  array: Array.isArray,
  string: (v) => typeof v === "string",
  integer: (v) => Number.isInteger(v),
  number: (v) => typeof v === "number" && Number.isFinite(v),
  null: (v) => v === null,
  boolean: (v) => typeof v === "boolean",
};
const KNOWN = new Set([
  "type", "const", "enum", "properties", "required", "additionalProperties", "patternProperties",
  "items", "minItems", "maxItems", "$ref", "description",
]);

function check(schema, value, at = "$") {
  for (const k of Object.keys(schema)) if (!KNOWN.has(k)) throw new Error(`${at}: keyword ${k} outside the subset`);
  if (schema.$ref) return check(SHAPES.$defs[schema.$ref.replace("#/$defs/", "")], value, at);
  const out = [];
  if (schema.type) {
    const types = [].concat(schema.type);
    if (!types.some((t) => TYPES[t](value))) return [`${at}: ${JSON.stringify(value)?.slice(0, 40)} is not ${types}`];
  }
  if ("const" in schema && value !== schema.const) out.push(`${at}: not ${schema.const}`);
  if (schema.enum && !schema.enum.includes(value)) out.push(`${at}: ${value} not in ${schema.enum}`);
  if (TYPES.object(value)) {
    const props = schema.properties ?? {};
    for (const k of schema.required ?? []) if (!(k in value)) out.push(`${at}: lacks ${k}`);
    for (const [k, item] of Object.entries(value)) {
      if (k in props) {
        out.push(...check(props[k], item, `${at}.${k}`));
        continue;
      }
      const matched = Object.entries(schema.patternProperties ?? {}).filter(([p]) => new RegExp(p).test(k));
      for (const [, s] of matched) out.push(...check(s, item, `${at}.${k}`));
      const extra = schema.additionalProperties ?? true;
      if (matched.length || extra === true) continue;
      if (extra === false) out.push(`${at}: has ${k}, not in the shape`);
      else out.push(...check(extra, item, `${at}.${k}`));
    }
  }
  if (Array.isArray(value)) {
    if ("minItems" in schema && value.length < schema.minItems) out.push(`${at}: too few items`);
    if ("maxItems" in schema && value.length > schema.maxItems) out.push(`${at}: too many items`);
    if (schema.items) value.forEach((item, i) => out.push(...check(schema.items, item, `${at}[${i}]`)));
  }
  return out;
}
const shape = (name, value) => check(SHAPES.$defs[name], value);

test("the check refuses an extra key, a missing key and a wrong type", () => {
  const row = recorded("team-figures-2026-part-0").teams;
  const one = Object.values(row)[0];
  assert.deepEqual(shape("team_figures_row", one), []);
  assert.notDeepEqual(shape("team_figures_row", { ...one, extra: 1 }), []);
  const { norm_epa, ...lacking } = one;
  void norm_epa;
  assert.notDeepEqual(shape("team_figures_row", lacking), []);
  assert.notDeepEqual(shape("team_figures_row", { ...one, year: "2026" }), []);
});

// --- the types ---

function typeMembers() {
  const path = new URL("../src/types/seasonFigures.ts", import.meta.url);
  const src = ts.createSourceFile("seasonFigures.ts", readFileSync(path, "utf8"), ts.ScriptTarget.Latest, true);
  const out = {};
  src.forEachChild((node) => {
    if (ts.isTypeAliasDeclaration(node) && ts.isTypeLiteralNode(node.type)) {
      out[node.name.text] = Object.fromEntries(
        node.type.members
          .filter((m) => ts.isPropertySignature(m) && m.name && ts.isIdentifier(m.name))
          .map((m) => [m.name.text, { optional: !!m.questionToken, type: m.type.getText(src) }])
      );
    }
  });
  return out;
}

test("the types name exactly the shapes' keys, optional only where the shape does not require it, null where the shape allows it", () => {
  const members = typeMembers();
  const pairs = {
    SeasonFiguresFile: "season_figures_file",
    NormEpaTable: "norm_epa_table",
    TeamFiguresPart: "team_figures_part",
    TeamFiguresRow: "team_figures_row",
  };
  for (const [type, def] of Object.entries(pairs)) {
    const schema = SHAPES.$defs[def];
    assert.deepEqual(Object.keys(members[type]).sort(), Object.keys(schema.properties).sort(), type);
    // The one key a shape does not require: a live season's season figures file's
    // event_digests (Choice 3), which a past season's file does not name.
    const optional = def === "season_figures_file" ? ["event_digests"] : [];
    assert.deepEqual(
      [...schema.required].sort(),
      Object.keys(schema.properties).filter((k) => !optional.includes(k)).sort(),
      def
    );
    for (const [key, m] of Object.entries(members[type])) {
      assert.equal(m.optional, optional.includes(key), `${type}.${key}`);
      const prop = schema.properties[key];
      const target = prop.$ref ? SHAPES.$defs[prop.$ref.replace("#/$defs/", "")] : prop;
      const nullable = [].concat(target.type ?? []).includes("null");
      assert.equal(/\bnull\b/.test(m.type), nullable, `${type}.${key}: ${m.type}`);
    }
  }
});

// --- the builders' recorded output ---

test("the builders' recorded season figures file and part have the shapes", () => {
  const figures = recorded("season-figures-2026");
  assert.deepEqual(shape("season_figures_file", figures), []);
  assert.equal(figures.year.year, 2026);
  const part = recorded("team-figures-2026-part-0");
  assert.deepEqual(shape("team_figures_part", part), []);
  assert.ok(Object.keys(part.teams).length > 10);
});

// --- the page suite's fixture states ---

const fx = await makeFixtures();
const objectsOf = (name) => {
  const out = {};
  for (const [key, obj] of fx.states[name].objects) {
    if (obj.kind === "sheet") continue;
    out[key] = JSON.parse(inflateSync(obj.body));
  }
  return out;
};
const NAMES = ["A", "B", "closed", "before", "lagging", "collected"];

test("every fixture state under both values serves the two families with the shapes", () => {
  for (const name of NAMES) {
    for (const value of SEASON_WIDE_VALUES) {
      const s = stateName(name, value);
      const objects = objectsOf(s);
      const figures = Object.entries(objects).filter(([k]) => /(^|\/)season_figures\/\d{4}/.test(k));
      const parts = Object.entries(objects).filter(([k]) => /(^|\/)team_figures\/\d{4}\.part=/.test(k));
      assert.ok(figures.length >= 3, s);
      for (const [k, v] of figures) assert.deepEqual(shape("season_figures_file", v), [], `${s} ${k}`);
      for (const [k, v] of parts) assert.deepEqual(shape("team_figures_part", v), [], `${s} ${k}`);
      // Through the index: each season's file, and each live season's 11 parts.
      for (const year of [2027, 2026, 2024]) assert.ok(fx.keyOf(s, `season_figures/${year}`), `${s} ${year}`);
      const liveSeasons = name === "closed" ? [2027] : [2027, 2026];
      for (const year of liveSeasons) {
        for (const start of [0, 1000, 10000]) {
          assert.ok(fx.states[s].index.blobs[`team_figures/${year}.part=${start}`], `${s} ${year} ${start}`);
        }
      }
      if (name === "closed") assert.equal(fx.states[s].index.blobs["team_figures/2026.part=0"], undefined);
    }
  }
});

const read = (s, path) => JSON.parse(inflateSync(fx.states[s].objects.get(`${fx.keyOf(s, path)}.bin`).body));

test("each season figures file carries its season's event files' year, and team 254's row is in its part", () => {
  for (const [event, year] of [["2027aaa", 2027], ["2027bbb", 2027], ["2026ccc", 2026], ["2024casj", 2024]]) {
    assert.deepEqual(read("A", `season_figures/${year}`).year, read("A", `event/${event}`).year, event);
  }
  for (const year of [2027, 2026]) {
    const row = read("A", "team/254").team_years.find((r) => r.year === year);
    assert.deepEqual(read("A", `team_figures/${year}.part=0`).teams["254"], row);
  }
});

test("under left_out, live seasons' files differ from embedded by exactly the old fields", () => {
  const { event, team } = SHAPES.left_out;
  for (const name of NAMES) {
    const [e, l] = [name, stateName(name, "left_out")];
    for (const key of ["2027aaa", "2027bbb", "2026ccc", "2024casj"]) {
      const live = key.startsWith("2027") || (key === "2026ccc" && name !== "closed");
      const [full, out] = [read(e, `event/${key}`), read(l, `event/${key}`)];
      if (!live) {
        assert.deepEqual(out, full, `${name} ${key} keeps every field`);
        continue;
      }
      const expected = { ...full };
      for (const k of event.remove) delete expected[k];
      expected.team_events = full.team_events.map((te) => {
        const epa = { ...te.epa };
        for (const k of event.remove_in_each_team_event) delete epa[k.replace(/^epa\./, "")];
        return { ...te, epa };
      });
      assert.deepEqual(out, expected, `${name} ${key}`);
    }
    const [full, out] = [read(e, "team/254"), read(l, "team/254")];
    const expectedTeam = { ...full.team };
    for (const k of team.remove_in_team) delete expectedTeam[k];
    assert.deepEqual(out.team, expectedTeam);
    assert.deepEqual(
      out.team_years,
      full.team_years.map((r) =>
        r.year === 2027 ? Object.fromEntries(team.current_season_row_keeps.map((k) => [k, r[k]])) : r
      )
    );
    // The season figures files differ only by the event digests a live season's names, each
    // its own state's event files' (Choice 3); a past season's names none.
    const noDigests = (f) => {
      const { event_digests, ...rest } = f;
      void event_digests;
      return rest;
    };
    for (const path of ["season_figures/2027", "season_figures/2024", "team_figures/2027.part=0"]) {
      assert.deepEqual(noDigests(read(l, path)), noDigests(read(e, path)), `${name} ${path}`);
    }
    assert.equal("event_digests" in read(e, "season_figures/2024"), false, `${name} season_figures/2024`);
    for (const st of [e, l]) {
      const digests = read(st, "season_figures/2027").event_digests;
      assert.deepEqual(Object.keys(digests), ["2027aaa", "2027bbb"], `${st} season_figures/2027`);
      for (const [key, d] of Object.entries(digests)) {
        assert.equal(fx.keyOf(st, `event/${key}`).split(".").pop(), d, `${st} ${key}`);
      }
    }
  }
});

// --- the fake data address's per-key wait ---

test("a key given a wait is answered after a later request for another key", async () => {
  const { startFakeData } = await import("./pages/fakeData.mjs");
  const data = await startFakeData(fx.states, { waitMs: { "manifest.bin": 0 } });
  try {
    data.use("A");
    const slow = "live/season_figures/2027.bin";
    data.waitMs(slow, 150);
    const first = fetch(`${data.origin}/${slow}`);
    await data.received((p) => p === slow, 5000);
    const second = await fetch(`${data.origin}/live/event/2027aaa.bin`);
    assert.equal(second.status, 200);
    assert.equal((await first).status, 200);
    const [a, b] = [data.log.find((x) => x.path === slow), data.log.find((x) => x.path === "live/event/2027aaa.bin")];
    assert.ok(a.seq < b.seq && b.answeredSeq < a.answeredSeq, "the waited key is answered last");
    data.reset();
    const again = data.mark();
    await (await fetch(`${data.origin}/${slow}`)).arrayBuffer();
    await (await fetch(`${data.origin}/live/event/2027aaa.bin`)).arrayBuffer();
    const [c, d] = data.since(again);
    assert.ok(c.answeredSeq < d.seq, "reset clears the wait");
  } finally {
    await data.close();
  }
});
