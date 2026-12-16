// Installed in every page of the suite before any page script runs (addInitScript).
// It records, for the test to read from window.__ps:
//   - content drawn: the first moment the page kind's predicate holds, checked inside a
//     MutationObserver callback; it then calls the binding window.__psDrawn so the test
//     can mark the request log at that moment;
//   - the main column's text: every distinct text from navigation on, each with whether it
//     came before or after content drawn (the redraw detector);
//   - JSON.parse inputs of at least PARSE_MIN characters (the full season's text);
//   - the first table's text at content drawn (tableAtDrawn);
//   - Web Workers started;
//   - the page's fetches, started and not yet settled (fetches, fetchesOpen);
//   - early reads the page dropped without taking them (earlyDropped): the head script's
//     table window.__statboticsEarly is wrapped so that a key deleted without first being
//     read (the handover reads, then deletes; the drop only deletes) is recorded.
// For an in-site move the test sets S.drawn to null and S.expect to the new address;
// content drawn is then only taken at that address.
(() => {
  if (window.top !== window) return;
  const PARSE_MIN = 20000;
  const S = (window.__ps = {
    drawn: null,
    expect: null,
    texts: [],
    parses: [],
    workers: [],
    earlyDropped: [],
  });

  let early;
  const taken = new Set();
  Object.defineProperty(window, "__statboticsEarly", {
    configurable: true,
    get: () => early,
    set(v) {
      early =
        v && typeof v === "object"
          ? new Proxy(v, {
              get(t, k, r) {
                if (typeof k === "string") taken.add(k);
                return Reflect.get(t, k, r);
              },
              deleteProperty(t, k) {
                if (typeof k === "string" && k in t && !taken.has(k)) {
                  S.earlyDropped.push(k.replace(/^https?:\/\/[^/]+\//, "").replace(/\.bin$/, ""));
                }
                return Reflect.deleteProperty(t, k);
              },
            })
          : v;
    },
  });

  const main = () => document.querySelector("#__next .min-h-screen > :nth-child(2)");
  const text = () => (main() ? main().textContent || "" : "");
  const has = (sel) => !!(main() && main().querySelector(sel));
  const path = () => location.pathname;

  // What "content drawn" means for each page kind: the page's data is on screen.
  function drawn() {
    const p = path();
    const t = text();
    if (p === "/") return has("section b") && /rookie teams|Qual|Playoff/.test(t);
    if (p === "/teams") return has('tbody tr a[href^="/team/"]');
    if (p.startsWith("/team/")) return /Worldwide/.test(t);
    if (p.startsWith("/event/"))
      return has("tbody tr") && /Team Insights|Match Predictions|Insights/.test(t);
    if (p.startsWith("/match/")) return has("tbody tr") && /Win Probability/.test(t);
    if (p === "/events") return has('a[href^="/event/"]');
    if (p === "/records" || p.startsWith("/records/")) return has("[data-records-drawn]");
    return false;
  }

  function check() {
    const t = text();
    const last = S.texts[S.texts.length - 1];
    if (!last || last.text !== t) S.texts.push({ text: t, afterDrawn: S.drawn !== null });
    if (S.drawn !== null) return;
    if (S.expect && location.pathname !== S.expect) return;
    let ok = false;
    try {
      ok = drawn();
    } catch (e) {
      ok = false;
    }
    if (ok) {
      S.drawn = performance.now();
      S.tableAtDrawn = main().querySelector("tbody")?.textContent ?? null;
      if (window.__psDrawn) window.__psDrawn(location.pathname);
    }
  }
  new MutationObserver(check).observe(document, {
    subtree: true,
    childList: true,
    characterData: true,
  });

  const parse = JSON.parse;
  JSON.parse = function (s, r) {
    if (typeof s === "string" && s.length >= PARSE_MIN) {
      S.parses.push({ length: s.length, afterDrawn: S.drawn !== null });
    }
    return parse.call(this, s, r);
  };

  // The page's fetches: every one started (fetches) and those not yet settled
  // (fetchesOpen), so the suite can wait for the page's own work to end rather than for a
  // stretch of real time without requests.
  S.fetches = 0;
  S.fetchesOpen = 0;
  const F = window.fetch;
  if (F) {
    window.fetch = function (...args) {
      S.fetches += 1;
      S.fetchesOpen += 1;
      const p = F.apply(this, args);
      const done = () => {
        S.fetchesOpen -= 1;
      };
      p.then(done, done);
      return p;
    };
  }

  const W = window.Worker;
  if (W) {
    window.Worker = function (url, opts) {
      S.workers.push(String(url));
      return new W(url, opts);
    };
    window.Worker.prototype = W.prototype;
  }
})();
