// Intent reads in the browser: one set of listeners on the document sees every in-site
// link of every page and tells core/intent.ts when the pointer rests on one, presses it,
// or the keyboard focuses it. The reads themselves are the destination page's own
// (core/pageReads.ts), started through storage.tsx.
import { CURR_YEAR } from "../constants";
import { makeIntentReads } from "./core/intent";
import { startIntentRead } from "./storage";

// The address of the in-site link an event happened on, or null.
function linkPath(target: EventTarget | null): string | null {
  const el = target instanceof Element ? target.closest("a[href]") : null;
  if (!(el instanceof HTMLAnchorElement)) return null;
  if (el.origin !== window.location.origin || (el.target && el.target !== "_self")) return null;
  if (el.hasAttribute("download")) return null;
  return el.pathname;
}

let installed = false;

// Installs the listeners once per visit; returns nothing to undo, since they last as long
// as the page's scripts.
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
  });
  const opts = { capture: true, passive: true };
  // Over a link (mouse or pen) starts the dwell; over anything else ends it. A touch
  // presses at once (pointerdown), so its pointerover is not a hover.
  document.addEventListener(
    "pointerover",
    (e) => {
      if (e.pointerType !== "touch") intent.hover(linkPath(e.target));
    },
    opts
  );
  document.addEventListener(
    "pointerout",
    (e) => {
      if (!e.relatedTarget) intent.hover(null);
    },
    opts
  );
  document.addEventListener(
    "pointerdown",
    (e) => {
      const path = linkPath(e.target);
      if (path) intent.press(path);
    },
    opts
  );
  document.addEventListener(
    "focusin",
    (e) => {
      const path = linkPath(e.target);
      if (path) intent.focus(path);
    },
    opts
  );
}
