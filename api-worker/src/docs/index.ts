// The documentation pages (interfaces 16.6): static copies of the server's `/openapi.json`,
// `/docs`, `/redoc` and `/docs/oauth2-redirect`, written by backend/scripts/make_api_docs.py
// into src/docs/copies.ts. Written as a skeleton at phase 3's step 0; unit O1 builds it.

/** The copy's answer for a documentation path, or null when the path is no documentation page. */
export function docsAnswer(pathname: string, method: string): Response | null {
  void pathname;
  void method;
  throw new Error("not built");
}
