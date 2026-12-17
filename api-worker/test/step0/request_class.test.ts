// What each request's lines are counted under (interfaces 16.3, 16.7): the address the
// client asked, the request's size, and whether it is the synthetic test's. Fixed at
// phase 3's step 0 so R1 (who fills the facts) and L1 (who writes the lines) share it.
import { env } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { carriesCopyToken, LEGACY_API_HOST, requestClass, SYNTHETIC_AGENT_PREFIX } from "../../src/request_class";

const TEST_HOST = env.TEST_ADDRESS;

function req(url: string, headers: Record<string, string> = {}): Request {
  return new Request(url, { headers });
}

describe("requestClass", () => {
  it("a request at the test address is `test`, at another host `primary`", () => {
    expect(requestClass(req(`https://${TEST_HOST}/v3/team/254`), env, false).address).toBe("test");
    expect(requestClass(req("https://api-statbotics.popcornpenguins.com/v3/team/254"), env, false).address).toBe("primary");
  });

  it("a trusted request with no server headers (forwarded or test-forwarded) is `legacy`", () => {
    const r = req(`https://${TEST_HOST}/v3/team/254`, { "x-statbotics-client-ip": "192.0.2.1", "x-statbotics-client-ua": "x" });
    expect(requestClass(r, env, true).address).toBe("legacy");
  });

  it("a trusted copy is counted under the address it was copied from", () => {
    const copy = (address: string) =>
      req(`https://${TEST_HOST}/v3/team/254`, { "x-statbotics-address": address, "x-statbotics-server-status": "200" });
    expect(requestClass(copy(LEGACY_API_HOST), env, true).address).toBe("legacy");
    expect(requestClass(copy("api-statbotics.popcornpenguins.com"), env, true).address).toBe("primary");
  });

  it("headers of a request that is not trusted change nothing", () => {
    const r = req(`https://${TEST_HOST}/v3/team/254`, {
      "x-statbotics-address": LEGACY_API_HOST,
      "x-statbotics-client-ua": `${SYNTHETIC_AGENT_PREFIX}1`,
    });
    expect(requestClass(r, env, false)).toEqual({ address: "test", size: "ordinary", synthetic: false });
  });

  it("a list request with limit=1000 is `bulk`, its last value deciding; anything else `ordinary`", () => {
    const at = (path: string) => requestClass(req(`https://${TEST_HOST}${path}`), env, false).size;
    expect(at("/v3/matches?year=2026&limit=1000")).toBe("bulk");
    expect(at("/v3/matches?limit=1000&limit=10")).toBe("ordinary");
    expect(at("/v3/matches?limit=10&limit=1000")).toBe("bulk");
    expect(at("/v3/matches?limit=999")).toBe("ordinary");
    expect(at("/v3/team/254?limit=1000")).toBe("ordinary");
    expect(at("/v3/site/upcoming_matches?limit=1000")).toBe("ordinary");
    expect(at("/v3/%6Datches?limit=1000")).toBe("bulk");
  });

  it("only the Worker's own copy token makes a request trusted", async () => {
    const r = (token?: string) =>
      req(`https://${TEST_HOST}/v3/`, token === undefined ? {} : { "x-statbotics-copy-token": token });
    expect(await carriesCopyToken(r(env.COPY_TOKEN), env)).toBe(true);
    expect(await carriesCopyToken(r("wrong"), env)).toBe(false);
    expect(await carriesCopyToken(r(), env)).toBe(false);
    expect(await carriesCopyToken(r(""), { COPY_TOKEN: "" })).toBe(false);
  });

  it("the synthetic test is its client's user agent: the request's own, or a trusted request's client header", () => {
    const own = req(`https://${TEST_HOST}/v3/`, { "user-agent": `${SYNTHETIC_AGENT_PREFIX}1` });
    expect(requestClass(own, env, false).synthetic).toBe(true);
    const copied = req(`https://${TEST_HOST}/v3/`, {
      "user-agent": "statbotics-proxy",
      "x-statbotics-client-ua": `${SYNTHETIC_AGENT_PREFIX}1`,
      "x-statbotics-server-status": "200",
      "x-statbotics-address": "api-statbotics.popcornpenguins.com",
    });
    expect(requestClass(copied, env, true).synthetic).toBe(true);
    expect(requestClass(req(`https://${TEST_HOST}/v3/`, { "user-agent": "curl/8" }), env, false).synthetic).toBe(false);
  });
});
