// Summarizes a Chromium trace: main-thread time of the page's renderer between
// navigationStart and the "content-drawn" mark, by kind of work (self time).
const KINDS = [
  ["compile", /^(v8\.compile|v8\.compileModule|CompileScript|CompileCode|v8\.parseOnBackground|CacheScript|v8\.produceCache|v8\.deserializeOnBackground)/],
  ["gc", /GC|^V8\.GC/],
  ["script", /^(EvaluateScript|v8\.evaluateModule|FunctionCall|v8\.callFunction|v8\.run|TimerFire|EventDispatch|FireAnimationFrame|RunMicrotasks|FireIdleCallback|XHRReadyStateChange|XHRLoad|V8\.Execute|v8\.execute|ResourceReceivedData|HandlePostMessage|ScheduleStyleInvalidationTracking)$/],
  ["parseHTML", /^ParseHTML$/],
  ["style", /^(UpdateLayoutTree|RecalculateStyles|ParseAuthorStyleSheet|InvalidateLayout|ScheduleStyleRecalculation)$/],
  ["layout", /^(Layout|IntersectionObserverController::computeIntersections|UpdateLayerTree)$/],
  ["paint", /^(Paint|PrePaint|Layerize|UpdateLayer|CompositeLayers|PaintImage|Decode Image|ImageDecodeTask|Commit|UpdateLayerTree)$/],
];

function kindOf(name) {
  for (const [k, re] of KINDS) if (re.test(name)) return k;
  return null;
}

function summarizeTrace(trace, site) {
  const ev = Array.isArray(trace) ? trace : trace.traceEvents;
  const marks = ev.filter((e) => e.name === "content-drawn" && (e.cat || "").includes("blink.user_timing"));
  if (!marks.length) return { error: "no content-drawn mark in trace" };
  const cdMark = marks[marks.length - 1];
  const pid = cdMark.pid;
  const tid = cdMark.tid;
  const navs = ev.filter(
    (e) =>
      e.name === "navigationStart" &&
      e.pid === pid &&
      e.ts <= cdMark.ts &&
      e.args && e.args.data && String(e.args.data.documentLoaderURL || "").startsWith(site)
  );
  if (!navs.length) return { error: "no navigationStart for the site in the page's renderer" };
  const t0 = navs[navs.length - 1].ts;
  const t1 = cdMark.ts;
  const xs = ev
    .filter((e) => e.pid === pid && e.tid === tid && e.ph === "X" && e.dur !== undefined && e.ts + e.dur > t0 && e.ts < t1)
    .sort((a, b) => a.ts - b.ts || b.dur - a.dur);
  const totals = { compile: 0, gc: 0, script: 0, parseHTML: 0, style: 0, layout: 0, paint: 0, other: 0 };
  const stack = [];
  const nodes = [];
  let busy = 0;
  const longTasks = [];
  const clip = (s, e) => Math.max(0, Math.min(e, t1) - Math.max(s, t0));
  // Self time: walk events in order with a stack of open events.
  for (const e of xs) {
    const end = e.ts + e.dur;
    while (stack.length && stack[stack.length - 1].end <= e.ts) stack.pop();
    const parent = stack[stack.length - 1];
    const own = kindOf(e.name);
    const kind = own || (parent ? parent.kind : "other");
    const node = { end, kind, self: clip(e.ts, end), name: e.name };
    if (parent) parent.self -= clip(e.ts, end);
    if (!parent) {
      busy += clip(e.ts, end);
      if (e.dur >= 50000) longTasks.push({ start: (e.ts - t0) / 1000, dur: e.dur / 1000 });
    }
    stack.push(node);
    nodes.push(node);
  }
  // A node's self time is its clipped duration less its direct children's (subtracted
  // above as each child arrived).
  for (const n of nodes) totals[n.kind] = (totals[n.kind] || 0) + Math.max(0, n.self);
  const ms = (v) => Math.round(v / 100) / 10;
  const out = { windowMs: ms(t1 - t0), busyMs: ms(busy), idleMs: ms(t1 - t0 - busy), longTasks };
  for (const k of Object.keys(totals)) out[k + "Ms"] = ms(totals[k]);
  return out;
}

module.exports = { summarizeTrace };
