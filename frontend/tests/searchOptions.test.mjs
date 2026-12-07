import assert from "node:assert/strict";
import { test } from "node:test";

import { buildSearchOptions } from "../src/pagesContent/searchOptions.ts";

const fmt = (t) => `#${t}`;

test("missing lists give no options instead of throwing", () => {
  assert.deepEqual(buildSearchOptions(undefined, undefined, fmt), []);
  assert.deepEqual(buildSearchOptions(null, [{ key: "2026cc", name: "Chezy" }], fmt), [
    { value: "/event/2026cc", label: "2026 Chezy" },
  ]);
});

test("active teams by number, then events newest year first", () => {
  const teams = [
    { team: "1678", name: "Citrus", active: true },
    { team: "254", name: "Poofs", active: true },
    { team: "9", name: "Gone", active: false },
  ];
  const events = [
    { key: "2024cc", name: "Chezy" },
    { key: "2026cc", name: "Chezy" },
  ];
  assert.deepEqual(
    buildSearchOptions(teams, events, fmt).map((o) => o.label),
    ["#254 | Poofs", "#1678 | Citrus", "2026 Chezy", "2024 Chezy"]
  );
  assert.deepEqual(
    events.map((e) => e.key),
    ["2024cc", "2026cc"],
    "the events list passed in is not reordered"
  );
});
