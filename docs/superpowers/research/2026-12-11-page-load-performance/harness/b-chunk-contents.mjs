// Strand B: which libraries each chunk holds, found by signature strings.
// Usage: node b-chunk-contents.mjs <frontend/out/_next/static/chunks>
import fs from "node:fs";
import path from "node:path";

const dir = process.argv[2];
const signatures = {
  highcharts: /Highcharts v?\d|highcharts\.com/,
  "highcharts-more": /highcharts-more|BubbleSeries|bubbleLegend/,
  nivo: /@nivo|nivo-|ResponsiveLine|ResponsiveBar|ResponsiveScatterPlot/,
  d3: /d3-scale|d3-shape|scaleLinear|curveMonotoneX/,
  "react-spring": /react-spring|useSpring/,
  "tanstack-table": /getSortedRowModel|getPaginationRowModel|getCoreRowModel/,
  pako: /pako|incorrect header check|invalid stored block lengths/,
  "idb-keyval": /keyval-store|keyval/,
  "react-select": /react-select|aria-live|onMenuOpen|menuPlacement/,
  "react-windowed-select": /WindowedSelect|windowThreshold/,
  "react-window": /react-window|VariableSizeList|FixedSizeList|overscanCount/,
  emotion: /@emotion|data-emotion|css-[a-z0-9]+-/,
  "react-csv": /text\/csv|CSVLink|uFEFF/,
  "react-icons": /GenIcon|stroke-width/,
  katex: /KaTeX|katex/,
  "react-markdown": /remark|rehype|micromark|mdast/,
  "prism/highlight": /prism|hljs|highlight\.js|refractor/,
  "react-debounce-input": /DebounceInput|debounceTimeout/,
  "simulation worker": /new Worker\(|import\.meta\.url/,
  "next-router": /__NEXT_DATA__|router\.isReady|prefetch\(/,
  "react-dom": /react-dom\.production|__SECRET_INTERNALS|ReactDOM/,
  daisyui: /daisyui/,
  "swagger/redoc": /swagger|redoc|SwaggerUI/,
  "date-fns/luxon": /date-fns|luxon|DateTime\.fromISO/,
  "help panels text": /contract 5\.2|teams\.insights|teams\.bubble/,
};

const files = [];
function walk(d) {
  for (const e of fs.readdirSync(d, { withFileTypes: true })) {
    const p = path.join(d, e.name);
    if (e.isDirectory()) walk(p);
    else if (p.endsWith(".js")) files.push(p);
  }
}
walk(dir);
for (const f of files.sort()) {
  const s = fs.readFileSync(f, "utf8");
  const hits = Object.entries(signatures)
    .filter(([, re]) => re.test(s))
    .map(([k]) => k);
  console.log(`${path.relative(dir, f)} (${(s.length / 1024).toFixed(1)} KiB raw): ${hits.join(", ")}`);
}
