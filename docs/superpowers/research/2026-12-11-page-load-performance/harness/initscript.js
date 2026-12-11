// Installed with addInitScript before any page script runs, in every document of the
// page. It records, in page time (performance.now()):
//   - content drawn: the first moment a page-kind predicate holds (cdDom, inside a
//     MutationObserver callback, so before the browser paints that DOM), then the end of
//     the next frame (cd: requestAnimationFrame, then a MessageChannel task, which runs
//     after that frame's style, layout and paint on the main thread);
//   - paint entries (FCP), LCP, long tasks, long animation frames (with script attribution);
//   - each *.bin body: when its arrayBuffer resolved, and the JSON.parse that consumed it
//     (inflate time is approximated as the gap between the two, parse time is exact);
//   - IndexedDB put calls (their synchronous cost, the structured clone);
//   - Web Worker creation and messages, each with the end of the next frame after it.
// The predicate arrives as a string: __PERF_SPEC__ is replaced by the harness.
(() => {
  if (window.top !== window) return;
  const SPEC = __PERF_SPEC__;
  const S = (window.__perf = {
    spec: SPEC,
    cdDom: null,
    cd: null,
    actionAt: null,
    armed: false,
    fcp: null,
    fp: null,
    lcp: [],
    longtasks: [],
    loaf: [],
    bins: [],
    idb: [],
    worker: [],
    iframeLoaded: null,
    errors: [],
  });
  let pred = SPEC ? new Function("return (" + SPEC + ");") : null;
  // The main column: the second child of the layout (the first is the navigation bar).
  window.__M = () => document.querySelector("#__next .min-h-screen > :nth-child(2)") || document.body;
  window.__P = (p) => location.pathname === p;
  window.__Pre = (p) => location.pathname.startsWith(p);
  window.__T = (re) => re.test((window.__M() || document.body).textContent || "");

  const afterNextFrame = (cb) =>
    requestAnimationFrame(() => {
      const ch = new MessageChannel();
      ch.port1.onmessage = () => cb(performance.now());
      ch.port2.postMessage(0);
    });

  function check() {
    if (!pred || S.cdDom !== null) return;
    let ok = false;
    try {
      ok = !!pred();
    } catch (e) {
      ok = false;
    }
    if (ok) {
      S.cdDom = performance.now();
      afterNextFrame((t) => {
        S.cd = t;
        try {
          performance.mark("content-drawn");
        } catch (e) {}
      });
    }
  }
  window.__check = check;
  new MutationObserver(check).observe(document, {
    subtree: true,
    childList: true,
    characterData: true,
  });
  document.addEventListener(
    "load",
    (e) => {
      if (e.target && e.target.tagName === "IFRAME" && S.iframeLoaded === null) {
        S.iframeLoaded = performance.now();
        check();
      }
    },
    true
  );

  // In-site moves and in-page actions: the harness arms the next click and sets a new
  // predicate; the timer starts at that click.
  window.__perfArm = (spec) => {
    pred = spec ? new Function("return (" + spec + ");") : null;
    S.spec = spec;
    S.cdDom = null;
    S.cd = null;
    S.actionAt = null;
    S.armed = true;
  };
  window.__perfStartNow = () => {
    S.actionAt = performance.now();
    S.armed = false;
    check();
  };
  document.addEventListener(
    "click",
    () => {
      if (S.armed) {
        S.actionAt = performance.now();
        S.armed = false;
      }
    },
    true
  );

  const po = (type, fn) => {
    try {
      new PerformanceObserver((l) => l.getEntries().forEach(fn)).observe({ type, buffered: true });
    } catch (e) {
      S.errors.push("observer " + type + ": " + e.message);
    }
  };
  po("paint", (e) => {
    if (e.name === "first-contentful-paint") S.fcp = e.startTime;
    if (e.name === "first-paint") S.fp = e.startTime;
  });
  po("largest-contentful-paint", (e) =>
    S.lcp.push({ t: e.startTime, size: e.size, el: e.element ? e.element.tagName : null })
  );
  po("longtask", (e) => S.longtasks.push({ start: e.startTime, dur: e.duration }));
  po("long-animation-frame", (e) =>
    S.loaf.push({
      start: e.startTime,
      dur: e.duration,
      blocking: e.blockingDuration,
      renderStart: e.renderStart,
      styleLayoutStart: e.styleAndLayoutStart,
      scripts: (e.scripts || []).map((s) => ({
        start: s.startTime,
        dur: s.duration,
        src: (s.sourceURL || "").replace(/^https:\/\/[^/]+/, "").slice(0, 90),
        fn: (s.sourceFunctionName || "").slice(0, 40),
        invoker: (s.invoker || "").slice(0, 60),
        type: s.invokerType,
        forcedLayout: s.forcedStyleAndLayoutDuration,
      })),
    })
  );

  // *.bin bodies and the JSON.parse that follows each.
  const pending = [];
  const origAB = Response.prototype.arrayBuffer;
  Response.prototype.arrayBuffer = function () {
    const url = this.url;
    const calledAt = performance.now();
    return origAB.call(this).then((b) => {
      if (/\.bin(\?|$)/.test(url)) pending.push({ url, calledAt, at: performance.now(), bytes: b.byteLength });
      return b;
    });
  };
  const origParse = JSON.parse;
  JSON.parse = function (s, r) {
    const t0 = performance.now();
    const out = origParse.call(this, s, r);
    const t1 = performance.now();
    if (pending.length && typeof s === "string" && s.length > 64) {
      const p = pending.shift();
      S.bins.push({
        url: p.url,
        bytes: p.bytes,
        chars: s.length,
        bodyCalledAt: p.calledAt,
        bodyAt: p.at,
        inflateMs: t0 - p.at,
        parseStart: t0,
        parseMs: t1 - t0,
      });
    }
    return out;
  };

  if (window.IDBObjectStore) {
    const op = IDBObjectStore.prototype.put;
    IDBObjectStore.prototype.put = function (v, k) {
      const t0 = performance.now();
      const r = op.call(this, v, k);
      S.idb.push({ key: String(k).slice(0, 90), at: t0, syncMs: performance.now() - t0 });
      return r;
    };
  }

  if (window.Worker) {
    const OW = window.Worker;
    const W = function (url, opts) {
      const w = new OW(url, opts);
      S.worker.push({ ev: "create", at: performance.now(), url: String(url).slice(0, 120) });
      w.addEventListener("message", () => {
        const rec = { ev: "msg", at: performance.now(), paintAt: null };
        S.worker.push(rec);
        afterNextFrame((t) => (rec.paintAt = t));
      });
      return w;
    };
    W.prototype = OW.prototype;
    window.Worker = W;
  }
})();
