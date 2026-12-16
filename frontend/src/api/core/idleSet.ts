// The idle set (design section 6, R6.1 to R6.6): after the first page of a visit has drawn
// its content and the browser is idle with no page read in flight, the site loads the
// bytes of a few small current-season files that the header's pages open with, once a
// visit (per tab). Nothing is inflated, parsed or stored by it: each file goes through the
// byte-only path (`headStart`, which asks nothing for a file the page holds as current),
// and the page that later needs the file reads it by the one read function with its own
// freshness. The reader's place is looked up by the visit's one lookup (home/place.ts),
// which keeps it for the visit. Erasable TypeScript; it imports only other import-free
// modules, by their .ts path, and takes the browser's parts as arguments.
import type { ContentStart } from "./contentDrawn";
import type { Connection } from "./intent";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { savesData } from "./intent.ts";
import type { FileRead, HeaderDestination } from "./pageReads";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { pageFiles, recordsFirstSource } from "./pageReads.ts";

// The header pages whose first files make the idle set. Matches is left out (its list is
// live and changes every minute), and so is the full season's team list (407 KB for 2027):
// a header link's intent read starts them.
export function idleSetPages(currYear: number): HeaderDestination[] {
  return [
    { kind: "events", year: currYear },
    { kind: "teams", year: currYear },
    { kind: "home" },
    { kind: "records", source: recordsFirstSource(currYear) },
  ];
}

// The idle set's files: those pages' first files, by the one function per page kind.
// `followsTeam` adds each team's events (the Events order of a reader who follows a team).
export function idleSetFiles(ctx: { currYear: number; followsTeam: boolean }): FileRead[] {
  return idleSetPages(ctx.currYear).flatMap((d) => pageFiles(d, ctx));
}

export type IdleSetDeps = {
  currYear: number;
  // navigator.connection where the browser has it.
  connection: () => Connection;
  // Runs fn once the first page's content is drawn and painted, or at the bound, telling it
  // which (ContentDrawn).
  whenDrawn: (fn: (start: ContentStart) => void) => void;
  // Runs fn at the browser's next idle moment with no page read in flight.
  whenQuiet: (fn: () => void) => void;
  // True once per visit (per tab): the first call marks the visit as having its idle set.
  takeVisit: () => boolean;
  followsTeam: () => boolean;
  // A file's bytes into the browser's cache, unless the page holds it as current. It
  // resolves also when the network read fails: the page that needs the file reads it.
  headStart: (f: FileRead) => Promise<void>;
  // The visit's lookup of the reader's place, which keeps what it finds.
  findPlace: () => Promise<unknown>;
};

// Starts the idle set once, when its time comes. None under save-data or a 2g connection,
// and none on a page load whose content never drew (the bound started its collector, R6.1):
// such a page has nothing to head-start from. The visit is not marked, so a later page load
// of the visit whose content draws starts it.
export function startIdleSet(deps: IdleSetDeps): void {
  deps.whenDrawn((start) => {
    if (start !== "drawn") return;
    deps.whenQuiet(() => {
      if (savesData(deps.connection()) || !deps.takeVisit()) return;
      const files = idleSetFiles({ currYear: deps.currYear, followsTeam: deps.followsTeam() });
      for (const f of files) void deps.headStart(f);
      void deps.findPlace();
    });
  });
}

// The count of the page's reads in flight, and the idle moments that wait for none.
// `when(fn)` runs fn at the first idle moment at which no page read is in flight.
export function makeQuiet(idle: (fn: () => void) => void) {
  let open = 0;
  let waiting: (() => void)[] = [];

  function check() {
    idle(() => {
      if (open > 0) return;
      const due = waiting;
      waiting = [];
      due.forEach((fn) => fn());
    });
  }

  return {
    track<P>(read: Promise<P>): Promise<P> {
      open += 1;
      return read.finally(() => {
        open -= 1;
        if (open === 0 && waiting.length) check();
      });
    },
    when(fn: () => void): void {
      waiting.push(fn);
      if (open === 0) check();
    },
  };
}
