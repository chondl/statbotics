// The API Worker's failure check and /info held to the vectors the Python wrote
// (backend/tests/data/failure_check_vectors.json, the watcher-in-production plan,
// interface 11): for every case, the same status and verdict, the same FAILURES in /info, and
// on a first check one alert per newly failing source and reason, titled as the Python titles
// it.
import { describe, expect, it } from "vitest";
import { failureCheckAnswer, infoAnswer } from "../../src/failure_check";
import { CASES, deps, plant } from "./fixture";

const URL_BASE = "https://api-statbotics.popcornpenguins.com/v3/data/failures";

function asked(since: string | null): URL {
  const url = new URL(URL_BASE);
  if (since !== null) url.searchParams.set("since", since);
  return url;
}

// The alerts the Python sends for a verdict: one per `source:reason`, in order of first
// appearance, titled by the last item of that key (failures.alert's dictionary).
function expectedAlerts(c: (typeof CASES)[number]): string[] {
  const byKey = new Map<string, string>();
  c.expect.verdict.failing.forEach((i, n) => byKey.set(`${i.source}:${i.reason}`, c.expect.titles[n]));
  return [...byKey.values()];
}

describe("the failure check's vectors", () => {
  it("hold cases made by the Python and cases written from the contract", () => {
    expect(new Set(CASES.map((c) => c.from))).toEqual(new Set(["python", "contract"]));
    expect(CASES.length).toBeGreaterThan(30);
  });

  for (const c of CASES) {
    it(`${c.from}: ${c.name}`, async () => {
      await plant(c);
      const { deps: d, alerts } = deps(c.now, c.curr_year);
      const answer = await failureCheckAnswer(asked(c.since), d);
      const body = await answer.json();
      expect(answer.status).toBe(c.expect.status);
      expect(answer.headers.get("content-type")).toBe("application/json");
      expect(body).toEqual({ ...c.expect.verdict, since: c.since, release: "0".repeat(40) });
      expect(alerts.map((a) => a.title)).toEqual(expectedAlerts(c));

      const info = (await (await infoAnswer(d)).json()) as Record<string, unknown>;
      expect(info.FAILURES).toEqual(c.expect.failures);
    });
  }
});
