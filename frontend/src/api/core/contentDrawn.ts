// The page collector's start condition (requirements F13.6): the page's content is drawn,
// then the browser paints it. Import-free, erasable TypeScript.
//
// A page marks its content drawn from an effect of the part that shows it (`ContentDrawn` in
// src/components/ContentDrawn.tsx): effects run after React's commit, so the content's
// element is in the document. The paint that shows it ends the next frame: the start runs
// in the frame after that one. The content is the page's data, its status line or its
// "not found" line; a page with no data (a blog page) marks on its first draw.
//
// The bound, for a page whose content never draws (a page that throws before it draws, a
// part that marks nothing): the start runs CONTENT_DRAWN_LIMIT_MS after it was asked for.

export const CONTENT_DRAWN_LIMIT_MS = 10_000;

export function makeContentDrawn(deps: {
  frame: (fn: () => void) => void;
  timer: (fn: () => void, ms: number) => void;
}) {
  let marked = false;
  let painted = false;
  // Every start asked for and not yet run (the page collector, the idle set), each once.
  let waiting: (() => void)[] = [];

  function runOne(fn: () => void) {
    if (!waiting.includes(fn)) return;
    waiting = waiting.filter((w) => w !== fn);
    fn();
  }

  function run() {
    const due = waiting;
    waiting = [];
    due.forEach((fn) => fn());
  }

  return {
    // The page's content is in the document.
    mark(): void {
      if (marked) return;
      marked = true;
      deps.frame(() =>
        deps.frame(() => {
          painted = true;
          run();
        })
      );
    },
    // Runs `fn` once: when the content has been drawn and painted, or at the bound.
    whenDrawn(fn: () => void): void {
      if (painted) {
        fn();
        return;
      }
      const once = () => fn();
      waiting.push(once);
      deps.timer(() => runOne(once), CONTENT_DRAWN_LIMIT_MS);
    },
  };
}
