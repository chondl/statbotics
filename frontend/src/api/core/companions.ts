// The store's companion reads (the season-file design, "Pages"). A file with a companion (an
// event file, `companion` on its freshness) is read with its companion file (its season's
// season figures file): every network read of the file (a page's, an intent read's, the
// current-season team page's) reads the companion at the same address (live copy, index, or
// both in a probe), in the same stage, so a stored companion is never older than a stored
// file it belongs to. A file drawn with no request has its companion read on its own, judged
// by that file's windows. The companion never takes its season's windows: a settled event's
// first view cannot take a copy stored days earlier under another event.
//
// Kept out of the store's module so that only the pages that read such files load it: the
// store (in every page's shared script) calls it through `Companions`, once a page has
// installed it with the store's `installCompanions` (api/seasonFiguresReads.ts).
// Import-free (type-only imports aside), erasable TypeScript.
import type { Fetched } from "./fetched";
import type { UnsettledWindow } from "./freshness";
import type { Address } from "./paths";
import type { Answer, Companions, Freshness, Look, MemoEntry, StoreCore } from "./store";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { isFresh } from "./freshness.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { addressFor } from "./paths.ts";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { heldWindows } from "./store.ts";

// What makes a file's companion: its path from the file's, and whether a copy of the file
// carries what the companion would add (then a copy drawn with no request reads none).
export type CompanionRule = {
  pathOf: (path: string) => string;
  carries: (data: unknown) => boolean;
};

// The companion of one read of a file that has one: started once, by whichever way the
// file's read goes (network: at the same address, in the same stage; a copy drawn with no
// request: read on its own, judged by the file's windows). `of`: the file's path.
type Co = {
  path: string;
  of: string;
  // Its look at the store, started with its file's (the same head start), so a healthy
  // store answers both before either reads the network.
  look: Look<unknown>;
  intent: boolean;
  started: boolean;
  answer: Promise<Answer>;
  resolve: (a: Promise<Answer>) => void;
};

export function makeCompanions(core: StoreCore, rule: CompanionRule): Companions {
  const { memo, begin, memoValid, lookStore, readWith, rehint } = core;

  // The companion of each read of a file in flight, by the file's path.
  const coOf = new Map<string, Co>();
  // The windows of the copy of each file the page holds, by its path (null: fresh).
  const heldWins = new Map<string, UnsettledWindow[] | null>();
  // Whether the copy of each file the page holds carries what its companion would add: its
  // companion is then not read (`notNeeded`).
  const heldCarries = new Map<string, boolean>();

  // The companion's address: where its file is read, by whether the page holds that file
  // fresh (a companion read with no copy of its own takes its file's copy's freshness).
  const atFileOf =
    (of: string) =>
    (heldFresh: boolean | null | undefined, now: number): Address =>
      addressFor(of, core.currYear, now, heldFresh ?? null);

  // The answer of a companion whose file's copy carries what it would add: no request is
  // made, and nothing draws this answer (readEventFile draws the event file's own fields
  // when they are there); it only ends the companion.
  function notNeeded(path: string): Answer {
    return { result: { status: "missing", path }, fetchedAt: core.now() };
  }

  // A shared read of the companion: a page's companion that shares a read an intent read
  // started, still in flight, does not inherit its failure (as readWith): when it fails, the
  // companion is read again at once by `again`, and only that read's failure is the page's.
  function shared(co: Co, hit: MemoEntry, again: () => Promise<Answer>): Promise<Answer> {
    if (!(hit.intent && !hit.done && !co.intent)) return hit.promise;
    return hit.promise.then((a) => (a.result.status === "ok" ? a : again()));
  }

  // The companion read at its file's address, in the same tick as the file's request. A
  // read of the companion in flight (another event of the season, read in the same stage)
  // is shared: one request.
  function net(c: object, address: Address, t: number) {
    const co = c as Co;
    if (co.started) return;
    co.started = true;
    const read = () =>
      begin(co.path, { kind: "given", windows: null }, co.intent, { now: true, at: () => address, t, look: co.look })
        .promise;
    const hit = memo.get(co.path);
    if (hit && !hit.done) return co.resolve(shared(co, hit, read));
    co.resolve(read());
  }

  // The companion of a file drawn with no request: read on its own, judged by the file's
  // windows; a held fresh file's companion at its live copy, a settled one's through the
  // index, whatever the companion's own copy.
  function alone(co: Co, windows: UnsettledWindow[] | null) {
    if (co.started) return;
    co.started = true;
    const freshness: Freshness<unknown> = { kind: "given", windows };
    const how = { held: isFresh(windows, core.now()), at: atFileOf(co.of), look: co.look };
    const read = () => begin(co.path, freshness, co.intent, how).promise;
    const hit = memo.get(co.path);
    co.resolve(hit && memoValid(hit, freshness) ? shared(co, hit, read) : read());
  }

  // The companion of a file whose copy carries what it would add: ended with no request.
  function skip(co: Co) {
    if (co.started) return;
    co.started = true;
    co.resolve(Promise.resolve(notNeeded(co.path)));
  }

  // A copy of the file, whose windows are `windows`, is in hand: the companion is read on
  // its own unless the copy carries what it adds.
  function hold(co: Co, path: string, data: unknown, windows: UnsettledWindow[] | null) {
    const carries = rule.carries(data);
    heldCarries.set(path, carries);
    if (carries) skip(co);
    else alone(co, windows);
  }

  // A read of the companion of the file at `of`: the companion of that file's read in
  // flight, else read on its own, judged by the windows of the copy of `of` the page holds
  // (fresh when it holds none); nothing, with no request, when that copy carries what the
  // companion would add. `viaRead`: a page read that shares an intent read's companion
  // reads again on its own when that failed, as readWith does.
  function readCompanion<T>(path: string, of: string, intent: boolean, viaRead: boolean): Promise<Fetched<T>> {
    const co = viaRead ? coOf.get(of) : undefined;
    if (co) {
      return co.answer.then((a) =>
        a.result.status !== "ok" && co.intent && !intent
          ? readCompanion<T>(path, of, intent, false)
          : (a.result as Fetched<T>)
      );
    }
    if (heldCarries.get(of)) return Promise.resolve(notNeeded(path).result as Fetched<T>);
    const windows = heldWins.has(of) ? (heldWins.get(of) as UnsettledWindow[] | null) : null;
    return readWith<T>(path, { kind: "given", windows }, intent, {
      held: isFresh(windows, core.now()),
      at: atFileOf(of),
    });
  }

  return {
    // A read of the file at `path` begins: its companion, with its look at the store.
    start(path: string, intent: boolean): object {
      let resolve: (a: Promise<Answer>) => void = () => undefined;
      const answer = new Promise<Answer>((r) => (resolve = r));
      const companion = rule.pathOf(path);
      const co: Co = {
        path: companion,
        of: path,
        look: lookStore(companion, path),
        intent,
        started: false,
        answer,
        resolve,
      };
      coOf.set(path, co);
      return co;
    },
    net,
    // The file's stored copy is drawn with no request.
    drawn<T>(co: object, path: string, freshness: Freshness<T>, data: T) {
      hold(co as Co, path, data, heldWindows(freshness, data));
    },
    // The file's read has ended: the companion's hint follows the file's windows. A failed
    // read whose companion never started (a read that threw) leaves the companion missing
    // with no request: the file's own status line is the page's.
    end<T>(path: string, c: object, freshness: Freshness<T>, a: Answer) {
      const co = c as Co;
      if (a.result.status === "ok") {
        // The page now holds the file's windows, for later reads of its companion.
        const windows = heldWindows(freshness, a.result.data as T);
        heldWins.set(path, windows);
        hold(co, path, a.result.data, windows);
        void co.answer.then(() => rehint(co.path, { kind: "given", windows }));
      } else if (!co.started) {
        co.started = true;
        co.resolve(Promise.resolve({ result: { status: "missing", path: co.path }, fetchedAt: core.now() }));
      }
      void co.answer.then(() => {
        if (coOf.get(path) === co) coOf.delete(path);
      });
    },
    read<T>(path: string, of: string, intent: boolean): Promise<Fetched<T>> {
      return readCompanion<T>(path, of, intent, true);
    },
  };
}
