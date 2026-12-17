// The documentation pages (interfaces 16.6): `/openapi.json`, `/docs`, `/redoc` and
// `/docs/oauth2-redirect` answered from the copies of the server's pages, which
// backend/tests/test_api_docs_copy.py holds to the server's app.
import { describe, expect, it } from "vitest";
import { COPIES } from "../../src/docs/copies";
import { docsAnswer } from "../../src/docs/index";

const PATHS = ["/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"];

function answer(path: string, method: string): Response {
  const response = docsAnswer(path, method);
  expect(response, `${method} ${path}`).not.toBeNull();
  return response as Response;
}

describe("docsAnswer", () => {
  it("the copies are the four paths", () => {
    expect(Object.keys(COPIES.pages).sort()).toEqual([...PATHS].sort());
  });

  it("each of the four paths answers its copy's bytes with the server's status and content type", async () => {
    for (const path of PATHS) {
      const response = answer(path, "GET");
      expect(response.status).toBe(200);
      expect(response.headers.get("content-type")).toBe(COPIES.pages[path].contentType);
      const bytes = new Uint8Array(await response.arrayBuffer());
      expect(bytes).toEqual(new TextEncoder().encode(COPIES.pages[path].body));
      expect(response.headers.get("content-length")).toBe(String(bytes.length));
    }
  });

  it("the server's content types: JSON for the schema, HTML for the pages", () => {
    expect(answer("/openapi.json", "GET").headers.get("content-type")).toBe("application/json");
    for (const path of ["/docs", "/redoc", "/docs/oauth2-redirect"]) {
      expect(answer(path, "GET").headers.get("content-type")).toBe("text/html; charset=utf-8");
    }
  });

  it("a HEAD is the server's: 200, the GET's content type and length, no body", async () => {
    for (const path of PATHS) {
      const response = answer(path, "HEAD");
      expect(response.status).toBe(200);
      expect(response.headers.get("content-type")).toBe(COPIES.pages[path].contentType);
      expect(response.headers.get("content-length")).toBe(
        String(new TextEncoder().encode(COPIES.pages[path].body).length),
      );
      expect(await response.text()).toBe("");
    }
  });

  it("another method is the server's 405", async () => {
    for (const path of PATHS) {
      for (const method of ["POST", "PUT", "DELETE", "PATCH", "OPTIONS"]) {
        const response = answer(path, method);
        expect(response.status).toBe(405);
        expect(response.headers.get("content-type")).toBe("application/json");
        expect(response.headers.get("allow")).toBe("GET, HEAD");
        expect(await response.text()).toBe('{"detail":"Method Not Allowed"}');
      }
    }
  });

  it("any other path is no documentation page", () => {
    for (const path of ["/", "/docs/", "/redoc/", "/openapi.json/", "/DOCS", "/docs/other", "/v3/", "/info"]) {
      expect(docsAnswer(path, "GET"), path).toBeNull();
    }
  });

  it("the page's reference to `/openapi.json` names the same address", async () => {
    // A path alone: the browser asks it at the address that served the page, so the API
    // Worker's page reads the API Worker's copy, at every address.
    const swagger = await answer("/docs", "GET").text();
    expect(swagger).toContain("url: '/openapi.json'");
    expect(swagger).toContain("window.location.origin + '/docs/oauth2-redirect'");
    const redoc = await answer("/redoc", "GET").text();
    expect(redoc).toContain('<redoc spec-url="/openapi.json">');
    for (const body of [swagger, redoc]) {
      expect(body).not.toMatch(/https?:\/\/[^"']*statbotics/);
    }
  });

  it("each answer is a new object, so a caller may add headers to it", () => {
    const first = answer("/docs", "GET");
    first.headers.set("x-statbotics-release", "0".repeat(40));
    expect(answer("/docs", "GET").headers.has("x-statbotics-release")).toBe(false);
  });
});
