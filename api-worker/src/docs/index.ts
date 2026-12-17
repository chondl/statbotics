// The documentation pages (interfaces 16.6): static copies of the server's `/openapi.json`,
// `/docs`, `/redoc` and `/docs/oauth2-redirect`, written by backend/scripts/make_api_docs.py
// into src/docs/copies.ts from the server's app. The pages load Swagger UI and ReDoc from
// the address FastAPI's pages name and ask `/openapi.json` by path alone, so each address
// that serves a page serves the schema it reads.
//
// Each method is answered as the server's app answers it: a GET with the copy, a HEAD with
// the GET's headers and no body (Starlette adds HEAD to a route that takes GET), any other
// method with the app's 405. A preflight (an OPTIONS with `Origin` and
// `Access-Control-Request-Method`) never reaches the app's route, and the caller answers it
// before asking here. A path with one slash too many is no documentation page here; the
// caller's slash redirect names the page.
import { COPIES } from "./copies";

const encoder = new TextEncoder();

// The bytes of each page, encoded once per isolate.
const BYTES: ReadonlyMap<string, Uint8Array> = new Map(
  Object.entries(COPIES.pages).map(([path, page]) => [path, encoder.encode(page.body)]),
);

/** The copy's answer for a documentation path, or null when the path is no documentation page. */
export function docsAnswer(pathname: string, method: string): Response | null {
  const bytes = BYTES.get(pathname);
  if (bytes === undefined) return null;
  const page = COPIES.pages[pathname];
  if (method === "GET" || method === "HEAD") {
    const headers = { "content-type": page.contentType, "content-length": String(bytes.length) };
    return new Response(method === "GET" ? bytes : null, { status: 200, headers });
  }
  const refused = COPIES.notAllowed;
  return new Response(refused.body, {
    status: refused.status,
    headers: { "content-type": refused.contentType, allow: refused.allow },
  });
}
