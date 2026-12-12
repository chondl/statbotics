// Intent reads: when a visitor shows intent to follow an in-site link to a team, event or
// match page, the destination page's first reads start (core/pageReads.ts). Intent is the
// pointer resting on the link for INTENT_DWELL_MS, pointer or touch down on it, or keyboard
// focus. Erasable TypeScript; the clock, timers, connection and the read come in as
// arguments.
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { FRESH_MS } from "./freshness.ts";
import type { Destination } from "./pageReads";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { destinationKey, destinationOf } from "./pageReads.ts";

// A pointer sweeping a table crosses a row in well under 50 ms; 80 ms leaves most of the
// 100 to 300 ms between pointing at a link and releasing the click.
export const INTENT_DWELL_MS = 80;
// The pointer rests on one link at a time; two covers the previous link's read still
// landing. An intent beyond the cap is dropped, not queued.
export const INTENT_MAX_IN_FLIGHT = 2;

export type IntentDeps = {
  currYear: number;
  now: () => number;
  setTimer: (fn: () => void, ms: number) => unknown;
  clearTimer: (handle: unknown) => void;
  // The address of the page shown.
  shownPath: () => string;
  // navigator.connection where the browser has it.
  connection: () => { saveData?: boolean; effectiveType?: string } | null | undefined;
  read: (destination: Destination) => Promise<unknown>;
};

export function makeIntentReads(deps: IntentDeps) {
  // When each destination's intent read started: one per destination per store lifetime.
  const started = new Map<string, number>();
  let inFlight = 0;
  let hovered: string | null = null;
  let timer: unknown = null;

  function saving(): boolean {
    const c = deps.connection();
    return (
      !!c && (c.saveData === true || c.effectiveType === "2g" || c.effectiveType === "slow-2g")
    );
  }

  function start(path: string) {
    const d = destinationOf(path, deps.currYear);
    if (!d || saving()) return;
    const key = destinationKey(d);
    const shown = destinationOf(deps.shownPath(), deps.currYear);
    if (shown && destinationKey(shown) === key) return;
    const t = deps.now();
    const at = started.get(key);
    if (at !== undefined && t - at < FRESH_MS) return;
    if (inFlight >= INTENT_MAX_IN_FLIGHT) return;
    started.set(key, t);
    inFlight += 1;
    let read: Promise<unknown>;
    try {
      read = deps.read(d);
    } catch (e) {
      read = Promise.resolve();
    }
    // A failed intent read is dropped: the page's own read sends its request as today.
    Promise.resolve(read)
      .catch(() => undefined)
      .then(() => {
        inFlight -= 1;
      });
  }

  function stopDwell() {
    if (timer !== null) deps.clearTimer(timer);
    timer = null;
  }

  return {
    // The pointer is now over the link to path, or over no link (null).
    hover(path: string | null) {
      if (path === hovered) return;
      stopDwell();
      hovered = path;
      if (path === null) return;
      timer = deps.setTimer(() => {
        timer = null;
        start(path);
      }, INTENT_DWELL_MS);
    },
    // Pointer or touch down on the link.
    press(path: string) {
      start(path);
    },
    // Keyboard focus on the link.
    focus(path: string) {
      start(path);
    },
  };
}
