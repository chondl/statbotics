// The failure check (`GET /v3/data/failures?since=<ISO>`) and `/info`, answered by the API
// Worker from the private bucket (the watcher-in-production design details, "Failures, the
// judging of sources, and no false alert", after W3; the plan's unit 6 and interface 11).
//
// The failure check answers 200 when nothing is failing, else 503, with each failing and
// standing item, as the server's route did (backend/src/failures/route.py as built), and sends
// one Sentry error for each `{source}:{reason}` newly failing (alert.ts). `/info` shows the
// release, every judged source's record, the switch record and the group it judges, the
// grant's calendar (which names the starter's release, the running watcher and the holder
// number), the row store holder this Worker runs with, the request list (the past-season runs
// and resynchronisations asked for and not yet taken) and the watcher's index header (the home
// of the past seasons' epochs). Nothing either shows holds a key or an address.
//
// The private bucket is the binding PRIVATE_BUCKET (wrangler.toml): read, and the alert
// record's conditional write.
import * as Sentry from "@sentry/cloudflare";
import { rowStore } from "../row_store";
import { json, notAllowed } from "../routes";
import type { Env } from "../types";
import { alert, FAILURE_CHECK_FIRST_STEP } from "./alert";
import type { Alert, AlertSink } from "./alert";
import {
  CALENDAR_KEY,
  INDEX_HEADER_KEY,
  parseCalendar,
  parseObject,
  readState,
  REQUESTS_KEY,
} from "./stored";
import type { State } from "./stored";
import { isIso } from "./stored";
import { parseIso, publicRecord, read, verdict } from "./verdict";

export { ALERTED_KEY } from "./stored";
export type { Alert, AlertSink } from "./alert";

export const FAILURE_CHECK_PATH = "/v3/data/failures";
export const INFO_PATH = "/info";
export const PATHS: ReadonlySet<string> = new Set([FAILURE_CHECK_PATH, INFO_PATH]);
// Seconds between two tries of the alert record's conditional write (the Python's
// RETRY_WAIT_S); tests set 0.
export const RETRY_WAIT_MS = 1000;

export type FailureEnv = Env & { PRIVATE_BUCKET?: R2Bucket };

export type Deps = {
  bucket: R2Bucket;
  now: () => number;
  // The current season, asked only when a change seen by the tick must be told apart by season.
  currYear: () => Promise<number>;
  release: string;
  holder: string;
  alert: AlertSink;
  retryWaitMs: number;
};

export function privateBucket(env: Env): R2Bucket {
  const bucket = (env as FailureEnv).PRIVATE_BUCKET;
  if (bucket === undefined) throw new Error("the binding PRIVATE_BUCKET is not set");
  return bucket;
}

/**
 * The current season: the row store's, which every publish of the writer sets from the
 * pipeline's CURR_YEAR (`curr_year` of its opening). A row store that names none has had no
 * publish, and the failure check cannot tell a current change from a trailing one: it raises.
 */
export async function currYearOf(env: Env): Promise<number> {
  const meta = await rowStore(env, "main").meta();
  if (meta.curr_year === null) throw new Error("the row store `main` names no current season");
  return meta.curr_year;
}

const SINCE_FORMAT = JSON.stringify({ detail: "since must be YYYY-MM-DDTHH:MM:SSZ" });

function sinceOf(url: URL): { since: string | null; at: number | null } | null {
  const since = url.searchParams.get("since");
  if (since === null || since === "") return { since: null, at: null };
  const at = parseIso(since);
  if (!isIso(since) || Number.isNaN(at) || new Date(at).toISOString().replace(".000Z", "Z") !== since) return null;
  return { since, at };
}

export async function failureCheckAnswer(url: URL, deps: Deps): Promise<Response> {
  const asked = sinceOf(url);
  if (asked === null) return json(400, SINCE_FORMAT);
  const r = await read(deps.bucket);
  const v = await verdict(r, deps.now(), asked.at, deps.currYear);
  await alert(v, deps.bucket, deps.alert, deps.retryWaitMs);
  const body = {
    ok: v.ok,
    checked: v.checked,
    since: asked.since,
    release: deps.release,
    paused_until: v.paused_until,
    failing: v.failing,
    standing: v.standing,
  };
  return json(v.failing.length === 0 ? 200 : 503, JSON.stringify(body));
}

function shown<T>(s: State<T>): T | { unreadable: true } | null {
  if (s.state === "ok") return s.value;
  if (s.state === "unreadable") return { unreadable: true };
  return null;
}

export async function infoAnswer(deps: Deps): Promise<Response> {
  const [r, calendar, requests, header] = await Promise.all([
    read(deps.bucket),
    readState(deps.bucket, CALENDAR_KEY, parseCalendar),
    readState(deps.bucket, REQUESTS_KEY, parseObject(REQUESTS_KEY)),
    readState(deps.bucket, INDEX_HEADER_KEY, parseObject(INDEX_HEADER_KEY)),
  ]);
  const body = {
    RELEASE_COMMIT: deps.release,
    WRITER_STATE: shown(r.writerState),
    JUDGED: r.group,
    ROW_STORE_HOLDER: deps.holder,
    CALENDAR: shown(calendar),
    REQUESTS: shown(requests),
    INDEX_HEADER: shown(header),
    FAILURES: publicRecord(r, deps.now()),
  };
  return json(200, JSON.stringify(body));
}

/**
 * The production sink: one Sentry error per alert, as the server's `failures.alert` sent it
 * (no exception; titled by the report rule with the first step as the message's second line;
 * fingerprint `["failure-check", source, reason]`; tags `part: pipeline`, `source`, `kind`,
 * `subject`, `reason`). With no DSN nothing is made and nothing sent, as the server does.
 */
export function sentrySink(s: { dsn: string; release: string }, ctx: Pick<ExecutionContext, "waitUntil">): { alert: AlertSink; flush: () => void } {
  let client: Sentry.CloudflareClient | null | undefined;
  const made = (): Sentry.CloudflareClient | null => {
    if (client !== undefined) return client;
    if (s.dsn === "") {
      client = null;
      return client;
    }
    const c = Sentry._INTERNAL_init({
      dsn: s.dsn,
      release: s.release,
      defaultIntegrations: false,
      integrations: [],
      dataCollection: { userInfo: false, cookies: false, httpHeaders: false, httpBodies: [], stackFrameVariables: false },
      sendClientReports: false,
      cacheClient: false,
    });
    if (c === undefined) throw new Error("the Sentry SDK made no client");
    client = c;
    return client;
  };
  return {
    alert: (a: Alert) => {
      const c = made();
      if (c === null) return;
      const scope = new Sentry.Scope();
      scope.setClient(c);
      scope.setLevel("error");
      scope.setFingerprint(["failure-check", a.source, a.reason]);
      const tags: Record<string, string> = { part: "pipeline", source: a.source };
      if (a.kind !== null) tags.kind = a.kind;
      if (a.subject !== null) tags.subject = a.subject;
      tags.reason = a.reason;
      scope.setTags(tags);
      c.captureMessage(`${a.title}\n${FAILURE_CHECK_FIRST_STEP}`, "error", undefined, scope);
    },
    flush: () => {
      const c = made();
      if (c !== null) ctx.waitUntil(c.flush(2000));
    },
  };
}

/** The answer to `/info` or the failure check at any address: a `GET`, else the server's 405. */
export async function answerPath(path: string, request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
  if (request.method !== "GET") return notAllowed(request.method);
  const sink = sentrySink({ dsn: env.SENTRY_DSN, release: env.RELEASE_COMMIT }, ctx);
  const deps: Deps = {
    bucket: privateBucket(env),
    now: () => Date.now(),
    currYear: () => currYearOf(env),
    release: env.RELEASE_COMMIT,
    holder: env.ROW_STORE_HOLDER,
    alert: sink.alert,
    retryWaitMs: RETRY_WAIT_MS,
  };
  try {
    return path === INFO_PATH ? await infoAnswer(deps) : await failureCheckAnswer(new URL(request.url), deps);
  } finally {
    sink.flush();
  }
}
