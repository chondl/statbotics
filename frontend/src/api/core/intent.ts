// Intent reads: when a visitor shows intent to follow an in-site link to a team, event or
// match page, or to a header page (Home, Teams, Events, Matches, Records), the destination
// page's first reads start (core/pageReads.ts). Intent is the
// pointer resting on the link for INTENT_DWELL_MS (a touch held as long counts the same,
// and a tap on release), a mouse or pen press, or keyboard focus resting on the link for
// INTENT_FOCUS_DWELL_MS. Erasable TypeScript; the clock, timers, connection, the read and
// the warning come in as arguments.
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { FRESH_MS } from "./freshness.ts";
import type { Destination } from "./pageReads";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { destinationKey, destinationOf } from "./pageReads.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { maxRequests } from "./paths.ts";

// A pointer sweeping a table crosses a row in well under 50 ms; 80 ms leaves most of the
// 100 to 300 ms between pointing at a link and releasing the click.
export const INTENT_DWELL_MS = 80;
// Tab presses moving through a list come 150 to 250 ms apart, and a held Tab repeats every
// 30 to 50 ms; focus resting 300 ms is a link the visitor stopped on.
export const INTENT_FOCUS_DWELL_MS = 300;
// Requests the intent reads may have in flight at once, each file read counted as the most
// requests its address can send (maxRequests): a current-season team page's first stage
// and one event file, or two links' reads.
export const INTENT_MAX_REQUESTS = 6;

// Runs one file read of an intent read when there is room for its requests. `beside`: the
// file a companion read is read beside (maxRequests).
export type Gate = <T>(path: string, run: () => Promise<T>, beside?: string) => Promise<T>;

export type IntentDeps = {
  currYear: number;
  now: () => number;
  setTimer: (fn: () => void, ms: number) => unknown;
  clearTimer: (handle: unknown) => void;
  // The address of the page shown.
  shownPath: () => string;
  // navigator.connection where the browser has it.
  connection: () => { saveData?: boolean; effectiveType?: string } | null | undefined;
  // The destination page's first reads, every file read through the gate. A failed
  // network read resolves (missing); a rejection or a throw is a fault.
  read: (destination: Destination, gate: Gate) => Promise<unknown>;
  // Reports a fault, once per visit.
  warn: (message: string, error: unknown) => void;
  // Loads ahead the code an intent read toward a team, event or match page needs (it
  // resolves once loaded); a rejection is a fault.
  prepare: () => Promise<unknown>;
};

// The in-site address a link leads to, or null: another origin, a link that opens
// elsewhere (a target other than _self) or a download starts nothing.
export function inSiteLinkPath(
  link: { origin: string; target: string; download: boolean; pathname: string },
  siteOrigin: string
): string | null {
  if (link.origin !== siteOrigin) return null;
  if (link.target && link.target !== "_self") return null;
  if (link.download) return null;
  return link.pathname;
}

export type Connection = { saveData?: boolean; effectiveType?: string } | null | undefined;

// Whether the browser asks to save data or reports a 2g connection: no head start then,
// neither intent reads nor the idle set (core/idleSet.ts).
export function savesData(c: Connection): boolean {
  return !!c && (c.saveData === true || c.effectiveType === "2g" || c.effectiveType === "slow-2g");
}

export function makeIntentReads(deps: IntentDeps) {
  // When each destination's intent read started: one per destination per store lifetime.
  const started = new Map<string, number>();
  let inFlight = 0;
  const waiting: { weight: number; go: () => void }[] = [];
  let warned = false;
  const dwell = { pointer: null as string | null, focus: null as string | null };
  const timers: { pointer: unknown; focus: unknown } = { pointer: null, focus: null };

  function fault(error: unknown) {
    if (warned) return;
    warned = true;
    deps.warn("Intent reads: unexpected error; intent reads may have stopped", error);
  }

  const saving = () => savesData(deps.connection());

  function drain() {
    while (
      waiting.length &&
      (inFlight === 0 || inFlight + waiting[0].weight <= INTENT_MAX_REQUESTS)
    ) {
      const next = waiting.shift();
      if (next) next.go();
    }
  }

  // A file read runs when its requests fit under the bound (or nothing is in flight);
  // otherwise it waits, in order.
  const gate: Gate = <T>(path: string, run: () => Promise<T>, beside?: string) => {
    const weight = maxRequests(path, deps.currYear, deps.now(), beside);
    return new Promise<T>((resolve, reject) => {
      const go = () => {
        inFlight += weight;
        // A throw in run() becomes this promise's rejection, passed on to the caller.
        const p = new Promise<T>((done) => done(run()));
        p.then(resolve, reject).finally(() => {
          inFlight -= weight;
          drain();
        });
      };
      if (!waiting.length && (inFlight === 0 || inFlight + weight <= INTENT_MAX_REQUESTS)) go();
      else waiting.push({ weight, go });
    });
  };

  function start(path: string) {
    const d = destinationOf(path, deps.currYear);
    if (!d || saving()) return;
    const key = destinationKey(d);
    const shown = destinationOf(deps.shownPath(), deps.currYear);
    if (shown && destinationKey(shown) === key) return;
    const t = deps.now();
    const at = started.get(key);
    if (at !== undefined && t - at < FRESH_MS) return;
    // A new destination starts only when the bound has room and nothing waits for it.
    if (waiting.length || inFlight >= INTENT_MAX_REQUESTS) return;
    started.set(key, t);
    // A failed network read resolves and is dropped: the page's own read sends its request
    // as today. Anything else is a fault in this path.
    guarded(() => deps.read(d, gate));
  }

  // The one place a throw or a rejection in this path becomes a fault (reported once).
  function guarded(run: () => Promise<unknown>) {
    try {
      run().catch(fault);
    } catch (e) {
      fault(e);
    }
  }

  function arm(kind: "pointer" | "focus", path: string | null, ms: number) {
    if (path === dwell[kind]) return;
    if (timers[kind] !== null) deps.clearTimer(timers[kind]);
    timers[kind] = null;
    dwell[kind] = path;
    if (path === null) return;
    timers[kind] = deps.setTimer(() => {
      timers[kind] = null;
      start(path);
    }, ms);
  }

  return {
    // The pointer is now over the link to path (a mouse or pen over it, or a touch held on
    // it), or over no link (null).
    hover(path: string | null) {
      arm("pointer", path, INTENT_DWELL_MS);
    },
    // A mouse or pen press, or a tap released, on the link.
    press(path: string) {
      start(path);
    },
    // Keyboard focus is now on the link to path (shown as focused), or on no link (null).
    focus(path: string | null) {
      arm("focus", path, INTENT_FOCUS_DWELL_MS);
    },
    // An unexpected error in the listeners.
    fault,
    // The destination pages' code, loaded ahead (never under save-data or 2g): a failure to
    // load it is a fault like any other in this path, and the intent read that needs it
    // asks for it again.
    prepare() {
      if (!saving()) guarded(deps.prepare);
    },
  };
}
