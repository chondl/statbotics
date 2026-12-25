// The grant's parser of the request list against the shared contract
// backend/tests/data/watcher_requests_contract.json, which the rig's adder
// (docs/superpowers/rig/deploy/requests_list.py) is held to as well: a rule changed on one side
// alone fails that side's contained test.
import { describe, expect, it } from "vitest";
import contract from "../../backend/tests/data/watcher_requests_contract.json";
import { BadRequests, parseRequests, REQUESTS_KEY, REQUESTS_SCHEMA } from "../src/requests";

describe("the request list's contract", () => {
  it("names the contract's key and schema", () => {
    expect(REQUESTS_KEY).toBe(contract.key);
    expect(REQUESTS_SCHEMA).toBe(contract.schema);
  });

  it("reads every valid list as written", () => {
    for (const list of contract.valid) {
      expect(parseRequests(JSON.stringify(list))).toEqual(list);
    }
  });

  it("refuses every invalid list whole", () => {
    for (const c of contract.invalid as { why: string; raw?: string; list?: unknown }[]) {
      const text = c.raw !== undefined ? c.raw : JSON.stringify(c.list);
      expect(() => parseRequests(text), c.why).toThrow(BadRequests);
    }
  });
});
