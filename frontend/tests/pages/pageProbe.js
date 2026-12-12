// Installed in every page of the suite before any page script runs (addInitScript).
// It records, for the test to read from window.__ps:
//   - content drawn: the first moment the page kind's predicate holds, checked inside a
//     MutationObserver callback; it then calls the binding window.__psDrawn so the test
//     can mark the request log at that moment;
//   - the main column's text: every distinct text from navigation on, each with whether it
//     came before or after content drawn (the redraw detector);
//   - JSON.parse inputs of at least PARSE_MIN characters (the full season's text);
//   - the first table's text at content drawn (tableAtDrawn);
//   - Web Workers started.
(() => {
  if (window.top !== window) return;
  const PARSE_MIN = 20000;
  const S = (window.__ps = { drawn: null, texts: [], parses: [], workers: [] });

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
    return false;
  }

  function check() {
    const t = text();
    const last = S.texts[S.texts.length - 1];
    if (!last || last.text !== t) S.texts.push({ text: t, afterDrawn: S.drawn !== null });
    if (S.drawn !== null) return;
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

  const W = window.Worker;
  if (W) {
    window.Worker = function (url, opts) {
      S.workers.push(String(url));
      return new W(url, opts);
    };
    window.Worker.prototype = W.prototype;
  }
})();
