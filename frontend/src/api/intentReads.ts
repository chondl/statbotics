// Intent reads in the browser: one set of listeners on the document sees every in-site
// link of every page and tells core/intent.ts what the visitor's pointer, touch and
// keyboard do on it. Scrolling is never intent: a touch that becomes a scroll is cancelled
// (pointercancel), a scroll that takes the link from under the pointer ends its dwell, and
// a link that arrives under a pointer at rest (the page moved, the pointer did not) starts
// none until the pointer moves. The reads themselves are the destination page's own
// (core/pageReads.ts), started through storage.tsx.
import { whenContentDrawn } from "../components/ContentDrawn";
import { CURR_YEAR } from "../constants";
import { inSiteLinkPath, makeIntentReads } from "./core/intent";
import { reportCaughtError } from "./errorReports";
import { prepareIntentReads, startIntentRead, whenQuiet } from "./storage";

// The address of the in-site link an event happened on, or null.
function linkPath(target: EventTarget | null): string | null {
  const el = target instanceof Element ? target.closest("a[href]") : null;
  if (!(el instanceof HTMLAnchorElement)) return null;
  return inSiteLinkPath(
    {
      origin: el.origin,
      target: el.target,
      download: el.hasAttribute("download"),
      pathname: el.pathname,
    },
    window.location.origin
  );
}

let installed = false;

// Installs the listeners once per visit; they last as long as the page's scripts.
export function installIntentReads(): void {
  if (installed || typeof document === "undefined") return;
  installed = true;
  const intent = makeIntentReads({
    currYear: CURR_YEAR,
    now: () => Date.now(),
    setTimer: (fn, ms) => window.setTimeout(fn, ms),
    clearTimer: (h) => window.clearTimeout(h as number),
    shownPath: () => window.location.pathname,
    connection: () =>
      (navigator as unknown as { connection?: { saveData?: boolean; effectiveType?: string } })
        .connection,
    read: startIntentRead,
    prepare: prepareIntentReads,
    // Once per visit: to the console, and to the page collector as a caught error (as a
    // lazily loaded part's missing code is), which sends it to Sentry. A readers' chunk that
    // is not served is such a fault.
    warn: (message, error) => {
      console.warn(message, error);
      reportCaughtError(error);
    },
  });

  // The readers of the team, event and match pages load once the first page's content is
  // drawn and the browser is idle with no page read in flight (as the idle set starts), so an
  // intent read toward one of those pages does not wait for their code. Not at the bound: a
  // page whose content never drew loads nothing more.
  whenContentDrawn((start) => {
    if (start === "drawn") whenQuiet(() => intent.prepare());
  });

  // Where the mouse or pen was at its last event: an event at the same place is a link that
  // moved under a pointer at rest (a wheel scroll), not the pointer moving.
  let lastX = NaN;
  let lastY = NaN;
  // The link the pointer's dwell is on (mouse, pen or a touch held), and where the pointer
  // is: a scroll ends the dwell only when it takes that link from under the pointer.
  let dwelt: string | null = null;
  let atX = NaN;
  let atY = NaN;
  const hover = (path: string | null, x: number, y: number) => {
    dwelt = path;
    atX = x;
    atY = y;
    intent.hover(path);
  };
  // A mouse or pen event: when the pointer itself moved, the link under it (or none) is
  // where its dwell is; when only the page moved under it, nothing new starts.
  const pointerAt = (e: PointerEvent) => {
    const moved = e.clientX !== lastX || e.clientY !== lastY;
    lastX = e.clientX;
    lastY = e.clientY;
    if (moved) hover(linkPath(e.target), e.clientX, e.clientY);
    else if (linkPath(e.target) !== dwelt) hover(null, e.clientX, e.clientY);
  };

  const on = <K extends keyof DocumentEventMap>(
    type: K,
    handle: (e: DocumentEventMap[K]) => void
  ) =>
    document.addEventListener(
      type,
      (e) => {
        try {
          handle(e);
        } catch (err) {
          intent.fault(err);
        }
      },
      { capture: true, passive: true }
    );

  // A touch is handled by its down, up and cancel. A move on the link the pointer is already
  // on (after a scroll brought it there) counts as the pointer moving onto it.
  on("pointermove", (e) => {
    if (e.pointerType !== "touch") pointerAt(e);
  });
  on("pointerover", (e) => {
    if (e.pointerType !== "touch") pointerAt(e);
  });
  on("pointerout", (e) => {
    if (!e.relatedTarget) hover(null, NaN, NaN);
  });
  on("pointerdown", (e) => {
    const path = linkPath(e.target);
    // A touch held on a link for the dwell is intent; one that becomes a scroll is not.
    if (e.pointerType === "touch") hover(path, e.clientX, e.clientY);
    else if (path) intent.press(path);
  });
  on("pointerup", (e) => {
    if (e.pointerType !== "touch") return;
    // A tap shorter than the dwell: its release is intent.
    const path = linkPath(e.target);
    if (path) intent.press(path);
    hover(null, NaN, NaN);
  });
  on("pointercancel", () => hover(null, NaN, NaN));
  // A scroll the visitor did not cause (the browser keeping content in place as the page
  // grows, a page scrolling itself) may come just after the pointer comes to rest: it ends
  // the dwell only if the link under the pointer is no longer the one dwelt on.
  on("scroll", () => {
    if (dwelt === null) return;
    if (linkPath(document.elementFromPoint(atX, atY)) !== dwelt) hover(null, NaN, NaN);
  });
  // Keyboard focus, shown as focused (not a mouse click's focus), resting on a link.
  on("focusin", (e) => {
    const path = linkPath(e.target);
    const shown = e.target instanceof Element && e.target.matches(":focus-visible");
    intent.focus(path && shown ? path : null);
  });
  on("focusout", () => intent.focus(null));
}
