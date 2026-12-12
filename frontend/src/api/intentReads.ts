// Intent reads in the browser: one set of listeners on the document sees every in-site
// link of every page and tells core/intent.ts what the visitor's pointer, touch and
// keyboard do on it. Scrolling is never intent: a touch that becomes a scroll is cancelled
// (pointercancel), a scroll ends any dwell, and a link that arrives under a pointer at rest
// (the page moved, the pointer did not) starts none. The reads themselves are the
// destination page's own (core/pageReads.ts), started through storage.tsx.
import { CURR_YEAR } from "../constants";
import { inSiteLinkPath, makeIntentReads } from "./core/intent";
import { startIntentRead } from "./storage";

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
    warn: (message, error) => console.warn(message, error),
  });

  // Where the mouse or pen was at its last event: a pointerover at the same place is a
  // link that moved under a pointer at rest (a wheel scroll), not the pointer moving.
  let lastX = NaN;
  let lastY = NaN;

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

  on("pointermove", (e) => {
    if (e.pointerType === "touch") return;
    lastX = e.clientX;
    lastY = e.clientY;
  });
  on("pointerover", (e) => {
    // A touch is handled by its down, up and cancel.
    if (e.pointerType === "touch") return;
    const moved = e.clientX !== lastX || e.clientY !== lastY;
    lastX = e.clientX;
    lastY = e.clientY;
    intent.hover(moved ? linkPath(e.target) : null);
  });
  on("pointerout", (e) => {
    if (!e.relatedTarget) intent.hover(null);
  });
  on("pointerdown", (e) => {
    const path = linkPath(e.target);
    // A touch held on a link for the dwell is intent; one that becomes a scroll is not.
    if (e.pointerType === "touch") intent.hover(path);
    else if (path) intent.press(path);
  });
  on("pointerup", (e) => {
    if (e.pointerType !== "touch") return;
    // A tap shorter than the dwell: its release is intent.
    const path = linkPath(e.target);
    if (path) intent.press(path);
    intent.hover(null);
  });
  on("pointercancel", () => intent.hover(null));
  on("scroll", () => intent.hover(null));
  // Keyboard focus, shown as focused (not a mouse click's focus), resting on a link.
  on("focusin", (e) => {
    const path = linkPath(e.target);
    const shown = e.target instanceof Element && e.target.matches(":focus-visible");
    intent.focus(path && shown ? path : null);
  });
  on("focusout", () => intent.focus(null));
}
