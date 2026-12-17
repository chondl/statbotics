// The legacy zone's Worker `statbotics-proxy`, in the legacy account. It redirects the
// site's legacy address to the primary site (path and query kept, REDIRECT_STATUS 301,
// or 302 for a staged cutover) and proxies the legacy API address to the server's
// run.app origin, for API clients that may not follow redirects.
//
// The copy (the server on Cloudflare, phase 2), as in primary.js: with COPY_REQUESTS "1",
// a GET to the API address that is not one of the pipeline's own calls is answered with
// the server's answer unchanged and, in event.waitUntil, sent again to the API Worker at
// the test address with the server's status, SHA-256 and time and the client's address
// and user agent. Nothing in the copy can change or delay the client's answer; a copy
// that fails is an exception of waitUntil.
//
// deploy.sh fills each placeholder below (a capitalised name between double underscores) and uploads the script; api-worker/test/q1/
// proxy.test.ts runs it. The secret COPY_TOKEN is a binding of the Worker
// (`make copy-token`), a global of this script.
const REDIRECT_HOST = "__LEGACY_FRONTEND_DOMAIN__";
const REDIRECT_TO = "https://__FRONTEND_DOMAIN__";
const REDIRECT_STATUS = __REDIRECT_STATUS__;
const MAP = {
  "__LEGACY_API_DOMAIN__": "__API_HOST__",
};
const COPY_REQUESTS = "__COPY_REQUESTS__";
const COPY_TO = "https://__TEST_ADDRESS__";

addEventListener("fetch", (event) => event.respondWith(handle(event)));

async function handle(event) {
  const request = event.request;
  const url = new URL(request.url);
  if (url.hostname === REDIRECT_HOST) {
    return Response.redirect(REDIRECT_TO + url.pathname + url.search, REDIRECT_STATUS);
  }
  const address = url.hostname;
  const origin = MAP[address];
  if (!origin) return new Response("Not found", { status: 404 });
  url.hostname = origin; url.protocol = "https:"; url.port = "";
  const started = Date.now();
  const answer = await fetch(url.toString(), request);
  if (copied(request, url)) {
    event.waitUntil(copy(request, url, address, answer.clone(), Date.now() - started));
  }
  return answer;
}

// The pipeline's own calls (/v3/data/…, /v3/site/update_curr_year) and every method but
// GET are not copied.
function copied(request, url) {
  return COPY_REQUESTS === "1" && request.method === "GET" &&
    !url.pathname.startsWith("/v3/data/") && url.pathname !== "/v3/site/update_curr_year";
}

// The copy is built afresh: only these headers, none of the client's passed through.
async function copy(request, url, address, answer, serverMs) {
  if (typeof COPY_TOKEN !== "string" || COPY_TOKEN === "") {
    throw new Error("copy: the Worker's secret COPY_TOKEN is not set");
  }
  const ip = request.headers.get("cf-connecting-ip");
  if (ip === null) throw new Error("copy: the request has no CF-Connecting-IP header");
  const digest = await crypto.subtle.digest("SHA-256", await answer.arrayBuffer());
  const headers = new Headers({
    "x-statbotics-copy-token": COPY_TOKEN,
    "x-statbotics-client-ip": ip,
    // A client that sends no user agent is copied with an empty one, as it asked.
    "x-statbotics-client-ua": request.headers.get("user-agent") === null ? "" : request.headers.get("user-agent"),
    "x-statbotics-address": address,
    "x-statbotics-server-status": String(answer.status),
    "x-statbotics-server-sha256": hex(digest),
    "x-statbotics-server-ms": String(serverMs),
  });
  const reply = await fetch(COPY_TO + url.pathname + url.search, { method: "GET", headers, redirect: "manual" });
  if (reply.body) await reply.body.cancel();
  if (reply.status === 401) throw new Error("copy: the API Worker refused the copy token (401)");
}

function hex(buffer) {
  return [...new Uint8Array(buffer)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
