// The suite reaches nothing outside the machine: the configuration refuses every
// outbound fetch (interfaces, section 12).
import { describe, expect, it } from "vitest";

describe("the suite's runtime", () => {
  it("a fetch to an outside address fails", async () => {
    // The configuration's outbound handler answers in place of the network: its refusal
    // arrives as a 500 that names it, and nothing leaves the machine.
    const r = await fetch("https://example.com/");
    expect(r.status).toBe(500);
    expect(await r.text()).toContain("outbound fetch refused in the API Worker's tests");
  });
});
