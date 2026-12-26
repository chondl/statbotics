// The measuring Worker of the watcher plan's unit 1: one Durable Object class whose container
// runs the measurement image (backend/watcher_measure), started at the size each request names
// (the `durable_object` scheduling policy picks image and size at each start). Deployed and
// removed by the rig (docs/superpowers/rig/deploy/measure_watcher.py) under the rehearsal's
// names only; every request carries the run's key, which only the rig holds.
//
//   POST /start?name=N&vcpu=V&memory_mib=M&rows=send|fake&r2=r2|none&ask=stand-in|none&mode=measure|hostcheck&label=L
//        starts the instance N and answers when its process first answers, with the times
//   GET  /status?name=N   the process's /status, and the instance's start and exit
//   GET  /hostcheck?name=N   the process's GET /hostcheck (mode=hostcheck: the host check's digests)
//   POST /run?name=N      the process's POST /run (the measurement)
//   POST /stop?name=N&kill=1   SIGKILL (destroy), or without kill SIGTERM
import { DurableObject } from "cloudflare:workers";

const PORT = 8080;
const DISK_MB = 8000;
const FIRST_ANSWER_WAIT_MS = 300000;

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function sameKey(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

export class MeasureBox extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.life = null;
  }

  async processFetch(path, init) {
    return this.ctx.container.getTcpPort(PORT).fetch(`http://measure${path}`, init);
  }

  async start(url) {
    const c = this.ctx.container;
    if (c.running) return json({ error: "already running" }, 409);
    const vcpu = Number(url.searchParams.get("vcpu"));
    const memoryMib = Number(url.searchParams.get("memory_mib"));
    const rows = url.searchParams.get("rows");
    const r2 = url.searchParams.get("r2");
    const label = url.searchParams.get("label");
    const ask = url.searchParams.get("ask");
    const mode = url.searchParams.get("mode");
    if (!(vcpu > 0) || !(memoryMib > 0) || !["send", "fake"].includes(rows) || !["r2", "none"].includes(r2) ||
        !["stand-in", "none"].includes(ask) || !["measure", "hostcheck"].includes(mode) || !label) {
      return json({ error: "vcpu, memory_mib, rows (send|fake), r2 (r2|none), ask (stand-in|none), mode (measure|hostcheck) and label are required" }, 400);
    }
    const env = { MEASURE_INSTANCE: label, MEASURE_ROWS: rows, MEASURE_R2: r2, MEASURE_ASK: ask, MEASURE_VCPU: String(vcpu),
                  MEASURE_MODE: mode };
    if (ask === "stand-in") {
      env.MEASURE_STAND_IN_URL = this.env.STAND_IN_URL;
      env.MEASURE_STAND_IN_KEY = this.env.STAND_IN_KEY;
    }
    if (rows === "send") env.ROW_STORE_TOKEN = this.env.ROW_STORE_TOKEN;
    if (r2 === "r2") {
      env.MEASURE_R2_ACCOUNT_ID = this.env.R2_ACCOUNT_ID;
      env.MEASURE_R2_KEY_ID = this.env.R2_KEY_ID;
      env.MEASURE_R2_SECRET = this.env.R2_SECRET;
    }
    const startedAt = Date.now();
    c.start({
      image: c.images[this.env.IMAGE_NAME],
      instance: { vcpu, memoryMib, diskMb: DISK_MB },
      env,
      enableInternet: true,
    });
    const startCallMs = Date.now() - startedAt;
    const life = { startedAt, startCallMs, firstAnswerMs: null, exit: null };
    this.life = life;
    c.monitor().then(
      () => { life.exit = { afterMs: Date.now() - startedAt, ok: true }; },
      (e) => { life.exit = { afterMs: Date.now() - startedAt, ok: false, error: String(e).slice(0, 500) }; },
    );
    await c.setInactivityTimeout(30 * 60 * 1000);
    let lastError = null;
    while (Date.now() - startedAt < FIRST_ANSWER_WAIT_MS && !life.exit) {
      try {
        const r = await this.processFetch("/status");
        if (r.ok) {
          life.firstAnswerMs = Date.now() - startedAt;
          return json({ startCallMs, firstAnswerMs: life.firstAnswerMs, status: await r.json() });
        }
        lastError = `status ${r.status}`;
      } catch (e) {
        // The process is not listening yet: the start is in progress. Asked again after 200 ms,
        // until the bound or the container's exit; either ends the start with its reason.
        lastError = String(e).slice(0, 300);
      }
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
    return json({ error: "no first answer", lastError, life }, 504);
  }

  async fetch(request) {
    // What throws is answered 500 with its text, so the rig's record names it (Cloudflare's
    // own page says only "error code: 1101"); nothing goes on after it.
    try {
      return await this.answer(request);
    } catch (e) {
      return json({ error: String(e).slice(0, 1000), stack: String(e && e.stack).slice(0, 2000) }, 500);
    }
  }

  async answer(request) {
    const url = new URL(request.url);
    const op = url.pathname;
    const c = this.ctx.container;
    if (op === "/start" && request.method === "POST") return this.start(url);
    if (op === "/status") {
      const out = { running: c.running, life: this.life, process: null };
      if (c.running) {
        const r = await this.processFetch("/status");
        out.process = r.ok ? await r.json() : { httpStatus: r.status };
      }
      return json(out);
    }
    if (op === "/hostcheck") {
      const r = await this.processFetch("/hostcheck");
      return json(await r.json(), r.status);
    }
    if (op === "/run" && request.method === "POST") {
      const r = await this.processFetch("/run", { method: "POST" });
      return json(await r.json(), r.status);
    }
    if (op === "/stop" && request.method === "POST") {
      if (!c.running) return json({ running: false });
      const at = Date.now();
      if (url.searchParams.get("kill") === "1") await c.destroy();
      else c.signal(15);
      return json({ stopped: true, kill: url.searchParams.get("kill") === "1", callMs: Date.now() - at });
    }
    if (op === "/images") return json({ images: c.images });
    return json({ error: "no such path" }, 404);
  }
}

export default {
  async fetch(request, env) {
    const given = (request.headers.get("authorization") || "").replace(/^Bearer /, "");
    if (!sameKey(given, env.MEASURE_KEY)) return json({ error: "refused" }, 401);
    const url = new URL(request.url);
    const name = url.searchParams.get("name");
    if (!name) return json({ error: "name is required" }, 400);
    const box = env.MEASURE_BOX.get(env.MEASURE_BOX.idFromName(name));
    return box.fetch(request);
  },
};
