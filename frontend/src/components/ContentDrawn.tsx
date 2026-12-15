import { useEffect } from "react";

import { type ContentStart, makeContentDrawn } from "../api/core/contentDrawn";

// The one start condition of the page, for this page load (src/api/core/contentDrawn.ts).
const gate = makeContentDrawn({
  frame: (fn) => window.requestAnimationFrame(() => fn()),
  timer: (fn, ms) => window.setTimeout(fn, ms),
});

// Runs `fn` once the page's content is drawn and painted, or at the bound, telling it which
// (_app.tsx starts the page collector so).
export function whenContentDrawn(fn: (start: ContentStart) => void): void {
  gate.whenDrawn(fn);
}

// Rendered by the part of a page that shows its content (its data, its status line or its
// "not found" line), in the same draw: its effect runs once that draw is in the document.
export default function ContentDrawn() {
  useEffect(() => gate.mark(), []);
  return null;
}
