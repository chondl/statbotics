import assert from "node:assert/strict";
import { test } from "node:test";

import {
  FOLLOW_KEY,
  dropOtherSeasons,
  readFollow,
  setRow,
  toggleEvent,
  toggleTeam,
  writeFollow,
} from "../src/home/follow.ts";

function memoryStorage(initial = {}) {
  const data = { ...initial };
  return {
    data,
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => {
      data[k] = String(v);
    },
  };
}

const blocked = {
  getItem: () => {
    throw new Error("SecurityError");
  },
  setItem: () => {
    throw new Error("QuotaExceededError");
  },
};

test("the key is the contract's", () => {
  assert.equal(FOLLOW_KEY, "statbotics.follow.v1");
});

test("no storage, blocked storage and bad JSON give the empty state", () => {
  const empty = { v: 1, events: [], teams: [], rows: {} };
  assert.deepEqual(readFollow(null), empty);
  assert.deepEqual(readFollow(blocked), empty);
  assert.deepEqual(readFollow(memoryStorage({ [FOLLOW_KEY]: "{not json" })), empty);
  assert.deepEqual(readFollow(memoryStorage({ [FOLLOW_KEY]: "[1,2]" })), empty);
});

test("entries of the wrong type are dropped, the rest kept", () => {
  const s = memoryStorage({
    [FOLLOW_KEY]: JSON.stringify({
      v: 1,
      events: ["2027cafr", 5, null, "2027cafr"],
      teams: [6238, "254", -1, 1.5, 6238],
      rows: { "2027cafr": "open", "2027casj": "closed", x: "maybe" },
    }),
  });
  assert.deepEqual(readFollow(s), {
    v: 1,
    events: ["2027cafr"],
    teams: [6238],
    rows: { "2027cafr": "open", "2027casj": "closed" },
  });
});

test("writes are guarded and round-trip", () => {
  assert.equal(writeFollow(null, { v: 1, events: [], teams: [], rows: {} }), false);
  assert.equal(writeFollow(blocked, { v: 1, events: [], teams: [], rows: {} }), false);
  const s = memoryStorage();
  const state = { v: 1, events: ["2027cafr"], teams: [254], rows: { "2027cafr": "closed" } };
  assert.equal(writeFollow(s, state), true);
  assert.deepEqual(readFollow(s), state);
});

test("toggles return a new state and leave the old one alone", () => {
  const a = { v: 1, events: [], teams: [], rows: {} };
  const b = toggleEvent(a, "2027cafr");
  assert.deepEqual(b.events, ["2027cafr"]);
  assert.deepEqual(a.events, []);
  assert.deepEqual(toggleEvent(b, "2027cafr").events, []);
  const c = toggleTeam(a, 6238);
  assert.deepEqual(c.teams, [6238]);
  assert.deepEqual(toggleTeam(c, 6238).teams, []);
  const d = setRow(a, "2027cafr", false);
  assert.deepEqual(d.rows, { "2027cafr": "closed" });
  assert.deepEqual(setRow(d, "2027cafr", true).rows, { "2027cafr": "open" });
  assert.deepEqual(a.rows, {});
});

test("followed events and row states of another season are dropped", () => {
  const s = {
    v: 1,
    events: ["2026wayak", "2027cafr"],
    teams: [6238],
    rows: { "2026wayak": "open", "2027cafr": "closed" },
  };
  assert.deepEqual(dropOtherSeasons(s, 2027), {
    v: 1,
    events: ["2027cafr"],
    teams: [6238],
    rows: { "2027cafr": "closed" },
  });
});
