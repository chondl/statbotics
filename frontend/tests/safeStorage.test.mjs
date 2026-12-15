import assert from "node:assert/strict";
import { test } from "node:test";

import { localStorageOrNull, readJson, writeJson } from "../src/utils/safeStorage.ts";

function memoryStorage() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
  };
}

const broken = {
  getItem: () => {
    throw new Error("denied");
  },
  setItem: () => {
    throw new Error("quota");
  },
};

test("values round-trip as JSON", () => {
  const s = memoryStorage();
  assert.equal(writeJson(s, "k", { v: 1, teams: [6238] }), true);
  assert.deepEqual(readJson(s, "k", null), { v: 1, teams: [6238] });
});

test("absent, unparsable, unavailable and failing storage give the fallback", () => {
  const s = memoryStorage();
  assert.equal(readJson(s, "none", true), true);
  s.setItem("bad", "{not json");
  assert.deepEqual(readJson(s, "bad", []), []);
  assert.equal(readJson(null, "k", 7), 7);
  assert.equal(readJson(broken, "k", 7), 7);
  assert.equal(writeJson(null, "k", 1), false);
  assert.equal(writeJson(broken, "k", 1), false);
});

test("localStorage blocked by the browser: its mere access throws, and the page gets null", () => {
  const blocked = {
    get localStorage() {
      throw new DOMException("The operation is insecure.", "SecurityError");
    },
  };
  assert.equal(localStorageOrNull(blocked), null);
  const s = memoryStorage();
  assert.equal(localStorageOrNull({ localStorage: s }), s);
  // No window (the export's build): null.
  assert.equal(localStorageOrNull(), null);
});
