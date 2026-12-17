// The legacy zone's Worker `statbotics-proxy`, in the legacy account. It redirects the
// site's legacy address to the primary site (path and query kept, REDIRECT_STATUS 301,
// or 302 for a staged cutover) and proxies the legacy API address to the server's
// run.app origin, for API clients that may not follow redirects.
//
// The copy (the server on Cloudflare, phase 2), as in primary.js: with COPY_REQUESTS "1",
// a GET to the API address that is not one of the pipeline's own calls is answered with
// the server's answer unchanged and, in event.waitUntil once the client has read the whole
// answer (hashed on its way, never held whole), sent again to the API Worker at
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
  if (!copied(request, url)) return answer;
  const serverMs = Date.now() - started;
  const passing = hashedOnTheWay(answer);
  event.waitUntil(copy(request, url, address, answer.status, passing.digest, serverMs));
  return passing.response;
}

// The client's answer, passed through chunk by chunk as the client reads it, each chunk
// hashed on its way: the proxy reads the server no faster than the client reads, so it
// holds no more of an answer than the chunk in hand, however large the answer or however
// slow the client. The digest is known when the client has read the whole answer; a
// client that stops reading before the end leaves no digest, and so no copy.
function hashedOnTheWay(answer) {
  const hash = new crypto.DigestStream("SHA-256");
  const hashing = hash.getWriter();
  if (answer.body === null) {
    return { response: answer, digest: hashing.close().then(() => hash.digest) };
  }
  const reader = answer.body.getReader();
  let ended;
  let stopped;
  const digest = new Promise((resolve, reject) => {
    ended = resolve;
    stopped = reject;
  });
  const body = new ReadableStream({
    async pull(controller) {
      let part;
      try {
        part = await reader.read();
      } catch (e) {
        stopped(e);
        throw e;
      }
      if (part.done) {
        controller.close();
        await hashing.close();
        ended(await hash.digest);
        return;
      }
      await hashing.write(part.value);
      controller.enqueue(part.value);
    },
    async cancel(reason) {
      stopped(new Error("copy: the client stopped reading the answer before its end"));
      await reader.cancel(reason);
    },
  }, { highWaterMark: 0 });
  return { response: new Response(body, answer), digest };
}

// The pipeline's own calls (/v3/data/…, /v3/site/update_curr_year) and every method but
// GET are not copied.
function copied(request, url) {
  return COPY_REQUESTS === "1" && request.method === "GET" &&
    !url.pathname.startsWith("/v3/data/") && url.pathname !== "/v3/site/update_curr_year";
}

// The copy is built afresh: only these headers, none of the client's passed through.
// It waits first for the client to have read the whole answer, so the digest's outcome is
// always awaited.
async function copy(request, url, address, status, hashed, serverMs) {
  const digest = await hashed;
  if (typeof COPY_TOKEN !== "string" || COPY_TOKEN === "") {
    throw new Error("copy: the Worker's secret COPY_TOKEN is not set");
  }
  const ip = request.headers.get("cf-connecting-ip");
  if (ip === null) throw new Error("copy: the request has no CF-Connecting-IP header");
  const headers = new Headers({
    "x-statbotics-copy-token": COPY_TOKEN,
    "x-statbotics-client-ip": ip,
    // A client that sends no user agent is copied with an empty one, as it asked.
    "x-statbotics-client-ua": request.headers.get("user-agent") === null ? "" : request.headers.get("user-agent"),
    "x-statbotics-address": address,
    "x-statbotics-server-status": String(status),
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
