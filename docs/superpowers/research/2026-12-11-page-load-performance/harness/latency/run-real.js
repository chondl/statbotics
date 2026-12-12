// Runs harness/run.js unchanged, with Chromium sent through delayproxy.py instead of
// Network.emulateNetworkConditions. Records go to harness/latency/data/, never to
// harness/data/, so strand A's report does not read them.
//
//   node harness/latency/run-real.js <real-profile> loads <scenario ids|focus> <runs> [modes]
//
// The proxy must already be listening with the settings of <real-profile>; its status
// file (harness/latency/proxy-status.json) is checked first and the run refuses on any
// mismatch.
const fs = require("fs");
const path = require("path");
const net = require("net");

// The real-latency profiles. addRtt is added to the container's own round trip to the
// Cloudflare edge (median 32 ms TCP connect, C-delivery.md), so the target round trip is
// about 32 + addRtt ms; validate.js measures what it actually was.
const REAL = {
  // No proxy, QUIC on, no emulation: strand A's direct, repeated in this session so the
  // proxy's own cost is not confused with the time of day or the edge.
  "direct-now": { proxy: false, cpu: 1 },
  "proxy-0":{ addRtt: 0, down: 0, up: 0, cpu: 1 }, // the proxy's own cost, against direct
  "real-50": { addRtt: 18, down: 50, up: 10, cpu: 1 }, // fixed home connection, upper end
  "real-100": { addRtt: 68, down: 50, up: 10, cpu: 1 }, // mobile or weak home connection
  "real-150-phone": { addRtt: 118, down: 9, up: 2, cpu: 4 }, // the phone profile, made real
};
module.exports = { REAL };
if (require.main !== module) return;

const HERE = __dirname;
const HARNESS = path.join(HERE, "..");
// PERF_LATENCY_DIR and PROXY_STATUS move the records and the status file (the
// after-the-build runs: harness/after/latency/data).
const OUT = process.env.PERF_LATENCY_DIR || path.join(HERE, "data");
const STATUS = process.env.PROXY_STATUS || path.join(HERE, "proxy-status.json");
const PORT = Number(process.env.DELAYPROXY_PORT || 18950);

const [profile, ...rest] = process.argv.slice(2);
const want = REAL[profile];
if (!want) {
  console.error("first argument must be one of: " + Object.keys(REAL).join(", "));
  process.exit(2);
}
let st;
if (want.proxy === false) {
  start();
  return;
}
try {
  st = JSON.parse(fs.readFileSync(STATUS, "utf8"));
} catch (e) {
  console.error("no proxy status at " + STATUS + ": start delayproxy.py with --status first");
  process.exit(2);
}
if (st.port !== PORT || st.add_rtt_ms !== want.addRtt || st.down_mbit !== want.down || st.up_mbit !== want.up) {
  console.error(`proxy settings ${JSON.stringify(st)} do not match profile ${profile} ${JSON.stringify(want)}`);
  process.exit(2);
}

const sock = net.connect(PORT, "127.0.0.1");
sock.on("error", () => {
  console.error("nothing listens on 127.0.0.1:" + PORT);
  process.exit(2);
});
sock.on("connect", () => {
  sock.destroy();
  start();
});

function start() {
  // 1. Chromium through the proxy, QUIC off (UDP cannot pass a SOCKS5 CONNECT proxy).
  if (want.proxy !== false) {
    const pw = require("/usr/local/lib/node_modules/@playwright/cli/node_modules/playwright-core");
    const launch = pw.chromium.launch.bind(pw.chromium);
    pw.chromium.launch = (opts = {}) =>
      launch(Object.assign({}, opts, {
        proxy: { server: "socks5://127.0.0.1:" + PORT },
        args: [...(opts.args || []), "--disable-quic"],
      }));
  }
  // 2. The profile, with no DevTools network emulation (latency 0 and throughput 0 mean
  //    "not throttled" to Chromium); only the CPU slowdown is kept.
  const { PROFILES } = require(path.join(HARNESS, "scenarios.js"));
  PROFILES[profile] = want.cpu > 1 ? { latency: 0, down: 0, up: 0, cpu: want.cpu } : null;
  // 3. Records to harness/latency/data/.
  const DATA = path.join(HARNESS, "data") + path.sep;
  fs.mkdirSync(OUT, { recursive: true });
  process.env.PERF_DATA_DIR = OUT;
  const write = fs.writeFileSync;
  fs.writeFileSync = (file, ...a) =>
    write(typeof file === "string" && file.startsWith(DATA) ? path.join(OUT, file.slice(DATA.length)) : file, ...a);
  // 4. run.js, with the profile name in its argument list.
  const [cmd, which, runs, modes] = rest;
  process.argv = [process.argv[0], path.join(HARNESS, "run.js"), cmd, which, profile, runs, ...(modes ? [modes] : [])];
  require(path.join(HARNESS, "run.js"));
}
