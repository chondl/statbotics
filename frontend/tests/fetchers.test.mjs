// Every prepared file a page reads, read through the real reader from a fake
// bucket built from the declared list (backend/tests/data/prepared_files.json).
// The fake fetch serves only the bucket origin; any other origin is recorded and
// throws, and every test checks that none was asked.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { deflateSync, inflateSync } from "node:zlib";

import { makeReader } from "../src/api/core/reader.ts";
import {
  addressFor,
  hasTeamYear,
  isListedTeam,
  matchFromEvent,
  paths,
  teamMatchesOf,
  teamYearIsBuilt,
  unlistedIsNotFound,
} from "../src/api/core/paths.ts";
import { recordsPaths } from "../src/api/core/records.ts";
import { liveKey, resolvePath } from "../src/api/core/resolve.ts";
import { eventsOrderFiles } from "../src/api/core/pageReads.ts";
import { EVENT_PLACES_FIRST_SEASON, TEAM_EVENTS_PATH } from "../src/api/core/teamEvents.ts";
import { TEAM_PART_STARTS, teamPartStart } from "../src/api/core/teamParts.ts";
import { readTeamWithFigures, teamFiguresPartPath } from "../src/api/core/teamFigures.ts";
import { yearFromPath } from "../src/api/yearFromPath.ts";

const declared = JSON.parse(
  readFileSync(new URL("../../backend/tests/data/prepared_files.json", import.meta.url), "utf8")
);

const BUCKET = "https://data.test";
const CURR = 2027;
const TRAILING = 2026;
const PAST = [2025, 2019]; // 2025 has a per-year epoch above the global one
const HIST_EPOCH = 2;
const HIST_EPOCHS = { 2025: 3 };
const TEAM = 1678;
const START = 1000;

const zip = (obj) => deflateSync(Buffer.from(JSON.stringify(obj)));
// The reader's digest (the backend's content_hash): the first 12 hex digits of the SHA-256.
const digest12 = async (bytes) => createHash("sha256").update(Buffer.from(bytes)).digest("hex").slice(0, 12);
// An ok result without an event file's digest, for tests about other things than it.
const undigested = (result) => {
  if (result.status !== "ok" || !("digest" in result)) return result;
  const { digest, ...rest } = result;
  void digest;
  return rest;
};
const undigestedRead = (r) => ({ ...r, result: undigested(r.result) });
// A result without what the read asked for (`read`), which the stale-index tests below check.
const bare = (result) => {
  const { read, ...rest } = result;
  void read;
  return rest;
};

function fill(template, year) {
  return template
    .replace("{year}", String(year))
    .replace("{event}", `${year}casj`)
    .replace("{team}", String(TEAM))
    .replace("{start}", String(START));
}

// One concrete path per declared file and season kind it exists for.
function declaredCases() {
  const cases = [];
  for (const file of declared.files) {
    for (const [kind, how] of Object.entries(file.resolve)) {
      const years =
        kind === "current" ? [CURR] : kind === "trailing" ? [TRAILING] : kind === "past" ? PAST : [null];
      for (const year of years) {
        cases.push({ template: file.path, kind, how, year, path: fill(file.path, year) });
      }
    }
  }
  return cases;
}

function buildBucket() {
  const objects = new Map();
  const blobs = {};
  const partBlobs = {};
  for (const c of declaredCases()) {
    if (c.path === "manifest.json") continue; // the index itself, below
    const body = zip({ path: c.path });
    if (c.how === "fixed") {
      objects.set(`${c.path}.bin`, body);
    } else if (c.how === "manifest" || c.how === "live" || c.how === "live_while_unsettled") {
      blobs[c.path] = `v2/${c.path}.a1b2c3`;
      objects.set(`${blobs[c.path]}.bin`, body);
      if (c.how !== "manifest") objects.set(`live/${c.path}.bin`, body);
    } else if (c.how === "hist") {
      const epoch = Math.max(HIST_EPOCHS[c.year] ?? 0, HIST_EPOCH);
      objects.set(`hist/${epoch}/${c.path}.bin`, body);
    } else if (c.how === "team_part") {
      partBlobs[c.path] = `v2/${c.path}.d4e5f6`;
      objects.set(`${partBlobs[c.path]}.bin`, body);
    } else {
      throw new Error(`unknown resolve kind ${c.how}`);
    }
  }
  const partKey = `v2/manifest/teams/${START}.0f1e2d`;
  objects.set(`${partKey}.bin`, zip({ start: START, end: START + 1000, blobs: partBlobs }));
  const teamParts = Object.fromEntries(
    declared.team_part_starts.map((s) => [String(s), s === START ? partKey : `v2/manifest/teams/${s}.000000`])
  );
  for (const s of declared.team_part_starts) {
    if (s !== START) objects.set(`v2/manifest/teams/${s}.000000.bin`, zip({ start: s, end: null, blobs: {} }));
  }
  const manifest = {
    schema: 2,
    cycle: "2027-03-20T17:31:02.412000+00:00",
    hist_epoch: HIST_EPOCH,
    hist_epochs: Object.fromEntries(Object.entries(HIST_EPOCHS).map(([k, v]) => [String(k), v])),
    trailing_year: TRAILING,
    chain_pending: false,
    blobs,
    team_parts: teamParts,
  };
  objects.set("manifest.bin", zip(manifest));
  return { objects, manifest };
}

function fakeWorld() {
  const { objects, manifest } = buildBucket();
  const calls = [];
  const foreign = [];
  // Keys whose answer waits until the test releases it, keys whose request fails on the
  // network, and keys whose body was read.
  const gates = new Map();
  const offline = new Set();
  // Keys whose next answer is an error status, or a network failure ("network").
  const failing = new Map();
  const bodies = [];
  // Bodies a client's own old copy answers for a key asked at its plain address (no query
  // string), as a client that ignores "no-cache" does; the data address itself ignores a
  // query string (seen Tue 12-15), so an address with one reaches the bucket's object.
  const clientCopies = new Map();
  let clock = 1_000_000;
  const fetch = async (url, init) => {
    const u = new URL(url);
    if (u.origin !== BUCKET) {
      foreign.push(url);
      throw new Error(`request outside the bucket: ${url}`);
    }
    const key = u.pathname.slice(1);
    calls.push(u.search ? { key, init, search: u.search } : { key, init });
    if (gates.has(key)) await gates.get(key);
    if (offline.has(key)) throw new TypeError("Failed to fetch");
    const failure = failing.get(key);
    failing.delete(key);
    if (failure === "network") throw new TypeError("Failed to fetch");
    if (failure) return { ok: false, status: failure, arrayBuffer: async () => new ArrayBuffer(0) };
    const body = !u.search && clientCopies.has(key) ? clientCopies.get(key) : objects.get(key);
    if (!body) return { ok: false, status: 404, arrayBuffer: async () => new ArrayBuffer(0) };
    const ab = body.buffer.slice(body.byteOffset, body.byteOffset + body.byteLength);
    return {
      ok: true,
      status: 200,
      arrayBuffer: async () => {
        bodies.push(key);
        return ab;
      },
    };
  };
  const hold = (key) => {
    let release;
    gates.set(key, new Promise((r) => (release = r)));
    return () => {
      gates.delete(key);
      release();
    };
  };
  const inflated = [];
  // The reads the reader recovered through a fresh index (what the collector would report).
  const recovered = [];
  const reader = makeReader({
    fetch,
    bucketUrl: BUCKET,
    currYear: CURR,
    inflate: (b) => {
      const text = inflateSync(Buffer.from(b)).toString("utf8");
      inflated.push(text);
      return text;
    },
    yearFromPath,
    now: () => clock,
    resolvePath,
    recovered: (r) => recovered.push(r),
    digest: digest12,
  });
  return {
    reader,
    recovered,
    objects,
    manifest,
    calls,
    foreign,
    inflated,
    bodies,
    hold,
    fail: (key, how) => failing.set(key, how),
    clientCopies,
    offline,
    advance: (ms) => {
      clock += ms;
    },
  };
}

test("every declared file reads from the bucket alone, for every season kind", async () => {
  const w = fakeWorld();
  const cases = declaredCases();
  assert.ok(cases.length > 20);
  for (const c of cases) {
    if (c.path === "manifest.json") {
      assert.equal((await w.reader.manifest()).schema, 2);
      continue;
    }
    const result =
      c.how === "fixed" ? await w.reader.readFixed(c.path) : await w.reader.read(c.path);
    assert.deepEqual(undigested(result), { status: "ok", data: { path: c.path } }, `${c.kind} ${c.path}`);
  }
  assert.deepEqual(w.foreign, []);
});

test("a file that is not in the bucket is missing, never fetched elsewhere", async () => {
  const w = fakeWorld();
  for (const path of ["event/2027nope", "event/2025nope", "team/1678/2018", "team/4414", "noteworthy_matches/2019x"]) {
    const result = await w.reader.read(path);
    assert.deepEqual(bare(result), { status: "missing", path, httpStatus: 404 }, path);
  }
  assert.deepEqual(bare(await w.reader.readFixed("home/nothing")), {
    status: "missing",
    path: "home/nothing",
    httpStatus: 404,
  });
  assert.deepEqual(w.foreign, []);
});

test("a missing file carries the answer's status, none when no answer arrived", async () => {
  // The status line reports it (requirements F13.6): the file's own answer, the index's
  // when the index cannot be read, null on a network failure.
  const w = fakeWorld();
  const key = (path) => `${w.manifest.blobs[path]}.bin`;
  w.fail(key("event/2027casj"), 503);
  assert.deepEqual(bare(await w.reader.read("event/2027casj")), { status: "missing", path: "event/2027casj", httpStatus: 503 });
  w.fail("live/event/2027casj.bin", "network");
  assert.deepEqual(bare(await w.reader.readLive("event/2027casj")), {
    status: "missing",
    path: "event/2027casj",
    httpStatus: null,
  });
  w.fail("home/live.bin", 500);
  assert.deepEqual(bare(await w.reader.readFixed("home/live")), { status: "missing", path: "home/live", httpStatus: 500 });
  // A probe: the live copy is absent and the versioned file's answer is an error.
  w.fail("live/event/2027casj.bin", 404);
  w.fail(key("event/2027casj"), 502);
  const probe = await w.reader.readProbe("event/2027casj");
  assert.deepEqual(bare(probe.result), { status: "missing", path: "event/2027casj", httpStatus: 502 });

  const fresh = fakeWorld();
  fresh.fail("manifest.bin", 403);
  const unreadable = await fresh.reader.read("event/2027casj");
  assert.deepEqual(unreadable, {
    status: "missing",
    path: "event/2027casj",
    httpStatus: 403,
    // No index could be read: no address, and an index of no cycle.
    read: { address: null, index: { cycle: null, from: "network" }, retried: false },
  });
  fresh.fail("manifest.bin", "network");
  assert.deepEqual(bare(await fresh.reader.read("teams/all")), { status: "missing", path: "teams/all", httpStatus: null });
});

test("a read that fails on the network or has an unreadable body is missing", async () => {
  // Every read ends in data or the status line (F6): a failed request is `missing`.
  const w = fakeWorld();
  w.offline.add(`${w.manifest.blobs["teams/all"]}.bin`);
  assert.deepEqual(bare(await w.reader.read("teams/all")), { status: "missing", path: "teams/all", httpStatus: null });
  w.objects.set("live/team_years/2027.limit=100.metric=epa.bin", Buffer.from("not zlib"));
  assert.deepEqual(bare(await w.reader.readLive("team_years/2027.limit=100.metric=epa")), {
    status: "missing",
    path: "team_years/2027.limit=100.metric=epa",
    httpStatus: 200,
  });
  // A probe whose two requests both fail.
  w.offline.add(LIVE_EVENT);
  w.offline.add(VERSIONED_EVENT);
  const probe = await w.reader.readProbe(EVENT);
  assert.deepEqual(
    { ...probe, result: bare(probe.result) },
    {
      result: { status: "missing", path: EVENT, httpStatus: null },
      address: `${BUCKET}/${VERSIONED_EVENT}`,
    }
  );
  assert.deepEqual(w.foreign, []);
});

test("a past year resolves by the epoch rule and never reads the index's entries or a part", async () => {
  const w = fakeWorld();
  await w.reader.read("event/2025casj");
  await w.reader.read("event/2019casj");
  await w.reader.read("team/1678/2025");
  const keys = w.calls.map((c) => c.key);
  assert.ok(keys.includes("hist/3/event/2025casj.bin"));
  assert.ok(keys.includes("hist/2/event/2019casj.bin"));
  assert.ok(keys.includes("hist/3/team/1678/2025.bin"));
  assert.ok(!keys.some((k) => k.startsWith("v2/manifest/teams/")));
});

test("the index is fetched with cache no-cache and kept for 60 seconds", async () => {
  const w = fakeWorld();
  await w.reader.read("events/2027");
  await w.reader.read("teams/all");
  const index = () => w.calls.filter((c) => c.key === "manifest.bin");
  assert.equal(index().length, 1);
  assert.deepEqual(index()[0].init, { cache: "no-cache" });
  w.advance(59_000);
  await w.reader.read("events/2026");
  assert.equal(index().length, 1);
  w.advance(2_000);
  await w.reader.read("events/2026");
  assert.equal(index().length, 2);
  const other = w.calls.find((c) => c.key.startsWith("v2/events/2027"));
  assert.equal(other.init, undefined, "versioned files use the ordinary cache");
});

test("a failed index read is not kept", async () => {
  const w = fakeWorld();
  const saved = w.objects.get("manifest.bin");
  w.objects.delete("manifest.bin");
  assert.equal((await w.reader.read("events/2027")).status, "missing");
  w.objects.set("manifest.bin", saved);
  assert.equal((await w.reader.read("events/2027")).status, "ok");
});

test("the index as a read's result: the one of the minute, else one request; missing when it cannot be read", async () => {
  const w = fakeWorld();
  const indexCount = () => w.calls.filter((c) => c.key === "manifest.bin").length;
  const first = await w.reader.index();
  assert.equal(first.status, "ok");
  assert.equal(first.data.schema, 2);
  assert.equal(indexCount(), 1, "no index held: one request");
  await w.reader.read("events/2027");
  assert.equal((await w.reader.index()).status, "ok");
  assert.equal(indexCount(), 1, "within the minute: no other request");
  w.advance(61_000);
  await w.reader.index();
  assert.equal(indexCount(), 2, "past its minute: read again");
  const failed = fakeWorld();
  failed.objects.delete("manifest.bin");
  assert.deepEqual(await failed.reader.index(), {
    status: "missing",
    path: "manifest",
    httpStatus: 404,
    read: { address: "manifest.bin", index: null, retried: false },
  });
});

test("a team part is read once for every team path it holds", async () => {
  const w = fakeWorld();
  await w.reader.read("team/1678");
  await w.reader.read("team/1678/2026");
  const partReads = w.calls.filter((c) => c.key.startsWith("v2/manifest/teams/"));
  assert.deepEqual(
    partReads.map((c) => c.key),
    ["v2/manifest/teams/1000.0f1e2d.bin"]
  );
});

test("readFixed with revalidate asks with cache no-cache", async () => {
  const w = fakeWorld();
  await w.reader.readFixed("home/live", { revalidate: true });
  await w.reader.readFixed("icons/2027/1000");
  assert.deepEqual(w.calls.map((c) => [c.key, c.init]), [
    ["home/live.bin", { cache: "no-cache" }],
    ["icons/2027/1000.bin", undefined],
  ]);
});

test("readLive asks with cache no-cache at live/{path}.bin", async () => {
  const w = fakeWorld();
  const event = await w.reader.readLive("event/2027casj");
  const part = await w.reader.readLive(`team_years/2027.part=${START}`);
  const home = await w.reader.readLive("home/live");
  assert.deepEqual(undigested(event), { status: "ok", data: { path: "event/2027casj" } });
  assert.deepEqual(part, { status: "ok", data: { path: `team_years/2027.part=${START}` } });
  assert.deepEqual(home, { status: "ok", data: { path: "home/live" } });
  assert.deepEqual(w.calls.map((c) => [c.key, c.init]), [
    ["live/event/2027casj.bin", { cache: "no-cache" }],
    [`live/team_years/2027.part=${START}.bin`, { cache: "no-cache" }],
    ["home/live.bin", { cache: "no-cache" }],
  ]);
  // Any answer but 200 is missing; nothing else is asked.
  assert.deepEqual(bare(await w.reader.readLive("event/2027nope")), {
    status: "missing",
    path: "event/2027nope",
    httpStatus: 404,
  });
  assert.equal(w.calls.length, 4);
  assert.deepEqual(w.foreign, []);
});

const tick = () => new Promise((r) => setImmediate(r));
const EVENT = "event/2027casj";
const LIVE_EVENT = "live/event/2027casj.bin";
const VERSIONED_EVENT = "v2/event/2027casj.a1b2c3.bin";

test("a probe that gets 404 asks for the versioned file as soon as the index is in hand, not after the 404", async () => {
  const w = fakeWorld();
  w.objects.delete(LIVE_EVENT); // a settled event: no live copy
  await w.reader.manifest(); // the index is already held (an in-site move)
  const release = w.hold(LIVE_EVENT);
  const p = w.reader.readProbe(EVENT);
  await tick();
  // The versioned request has started while the live copy has not answered.
  assert.deepEqual(
    w.calls.map((c) => c.key),
    ["manifest.bin", LIVE_EVENT, VERSIONED_EVENT]
  );
  release();
  assert.deepEqual(undigestedRead(await p), {
    result: { status: "ok", data: { path: EVENT } },
    address: `${BUCKET}/${VERSIONED_EVENT}`,
  });
  assert.deepEqual(w.calls.find((c) => c.key === LIVE_EVENT).init, { cache: "no-cache" });
});

test("a probe started before the index arrives asks for both together, and the versioned file once the index is in", async () => {
  const w = fakeWorld();
  w.objects.delete(LIVE_EVENT);
  const releaseLive = w.hold(LIVE_EVENT);
  const releaseIndex = w.hold("manifest.bin");
  const p = w.reader.readProbe(EVENT);
  await tick();
  assert.deepEqual(w.calls.map((c) => c.key).sort(), [LIVE_EVENT, "manifest.bin"].sort());
  releaseIndex();
  await tick();
  await tick();
  assert.ok(w.calls.some((c) => c.key === VERSIONED_EVENT), "the versioned read did not start when the index arrived");
  releaseLive();
  assert.equal((await p).result.status, "ok");
});

test("a probe whose live copy answers 200 first draws it and asks nothing through the index", async () => {
  const w = fakeWorld();
  const releaseIndex = w.hold("manifest.bin");
  const p = w.reader.readProbe(EVENT);
  await tick();
  releaseIndex();
  assert.deepEqual(undigestedRead(await p), { result: { status: "ok", data: { path: EVENT } }, address: null });
  assert.ok(!w.calls.some((c) => c.key === VERSIONED_EVENT));
});

test("a probe whose live copy answers 200 after the versioned request started draws the live copy and never reads the versioned body", async () => {
  const w = fakeWorld();
  await w.reader.manifest();
  const release = w.hold(LIVE_EVENT);
  const p = w.reader.readProbe(EVENT);
  await tick();
  assert.ok(w.calls.some((c) => c.key === VERSIONED_EVENT));
  release();
  assert.deepEqual(undigestedRead(await p), { result: { status: "ok", data: { path: EVENT } }, address: null });
  await tick();
  assert.ok(!w.bodies.includes(VERSIONED_EVENT), "the dropped versioned body was read");
});

test("liveKey leaves fixed paths at their own address", () => {
  assert.equal(liveKey("event/2027casj"), "live/event/2027casj");
  assert.equal(liveKey("team_years/2027.limit=100.metric=epa"), "live/team_years/2027.limit=100.metric=epa");
  assert.equal(liveKey("home/listing"), "home/listing");
  assert.equal(liveKey("icons/2027/0"), "icons/2027/0");
  assert.equal(liveKey("icon_sheets/2027/0"), "icon_sheets/2027/0");
});

test("addressFor: fixed for the current season's first-view files and held fresh events; probe for live-year events not held; index for team files, held settled events and past seasons", () => {
  const now = Date.UTC(2026, 11, 1); // before the 2026 trailing close instant
  const after = Date.UTC(2026, 11, 28, 8, 0); // the trailing close instant
  assert.equal(addressFor("home/live", CURR, now, null), "fixed");
  assert.equal(addressFor("home/listing", CURR, now, true), "fixed");
  assert.equal(addressFor("team_years/2027.limit=100.metric=epa", CURR, now, null), "fixed");
  assert.equal(addressFor("team_years/2027.part=4000", CURR, now, false), "fixed");
  assert.equal(addressFor("event/2027casj", CURR, now, true), "fixed");
  assert.equal(addressFor("event/2027casj", CURR, now, null), "probe");
  assert.equal(addressFor("event/2027casj", CURR, now, false), "index");
  assert.equal(addressFor("event/2026casj", CURR, now, null), "probe");
  assert.equal(addressFor("event/2026casj", CURR, now, true), "fixed");
  assert.equal(addressFor("event/2026casj", CURR, after, null), "index");
  assert.equal(addressFor("event/2026casj", CURR, after, true), "index");
  assert.equal(addressFor("event/2025casj", CURR, now, null), "index");
  assert.equal(addressFor("team/254", CURR, now, null), "index");
  assert.equal(addressFor("team/254", CURR, now, true), "index");
  assert.equal(addressFor("team_years/2027", CURR, now, null), "index");
  assert.equal(addressFor("team_years/2026.limit=100.metric=epa", CURR, now, null), "index");
  assert.equal(addressFor("team_years/2026.part=0", CURR, now, null), "index");
  assert.equal(addressFor("events/2027", CURR, now, null), "index");
});

test("prefetch fetches the resolved bytes and parses nothing", async () => {
  const w = fakeWorld();
  await w.reader.prefetch("team_years/2027");
  await w.reader.prefetch("team_years/2019");
  const keys = w.calls.map((c) => c.key);
  assert.deepEqual(keys, ["manifest.bin", "v2/team_years/2027.a1b2c3.bin", "hist/2/team_years/2019.bin"]);
  assert.equal(w.calls[1].init, undefined, "versioned files use the ordinary cache");
  assert.equal(w.inflated.length, 1, "only the index is inflated");
  assert.equal(JSON.parse(w.inflated[0]).schema, 2);
  // A file the index does not name fetches nothing and does not throw.
  await w.reader.prefetch("team_years/2027.nope");
  assert.equal(w.calls.length, 3);
  assert.deepEqual(w.foreign, []);
});

test("a file read at a fixed address is prefetched there, the URL the page's read asks for, without the index", async () => {
  const w = fakeWorld();
  await w.reader.prefetch(`team_years/${CURR}.limit=100.metric=epa`);
  await w.reader.prefetch("home/listing");
  await w.reader.prefetch("records/2019/holders");
  assert.deepEqual(
    w.calls.map((c) => [c.key, c.init]),
    [
      [`live/team_years/${CURR}.limit=100.metric=epa.bin`, undefined],
      ["home/listing.bin", undefined],
      ["records/2019/holders.bin", undefined],
    ]
  );
  assert.equal(w.inflated.length, 0, "nothing inflated");
});

test("a prefetch that fails on the network resolves, and the later read asks again", async () => {
  const w = fakeWorld();
  const file = `${w.manifest.blobs["team_years/2027"]}.bin`;
  w.fail(file, "network");
  assert.equal(await w.reader.prefetch("team_years/2027"), undefined);
  assert.deepEqual(await w.reader.read("team_years/2027"), { status: "ok", data: { path: "team_years/2027" } });
  assert.deepEqual(w.calls.filter((c) => c.key === file).length, 2);
});

test("the index unreadable during a background check: resolve answers unknown (null)", async () => {
  const w = fakeWorld();
  w.offline.add("manifest.bin");
  assert.equal(await w.reader.resolve("team_years/2027"), null);
  // An index the resolver cannot use (its resolution throws) is unknown too, never an
  // error out of the background check.
  const broken = makeReader({
    fetch: async () => ({ ok: true, status: 200, arrayBuffer: async () => new ArrayBuffer(0) }),
    bucketUrl: BUCKET,
    currYear: CURR,
    inflate: () => JSON.stringify({ schema: 2, blobs: {} }),
    yearFromPath,
    now: () => 0,
    resolvePath: () => {
      throw new TypeError("an index of an unknown shape");
    },
    recovered: () => assert.fail("nothing is recovered here"),
    digest: digest12,
  });
  assert.equal(await broken.resolve("team_years/2027"), null);
  w.offline.delete("manifest.bin");
  // Once the index can be read, the same check gets the file's address.
  assert.match(await w.reader.resolve("team_years/2027"), new RegExp(`${w.manifest.blobs["team_years/2027"]}\\.bin$`));
});

test("a past season's prefetch never asks for the index itself: it uses the browser's copy unless the reader holds a current one", async () => {
  const w = fakeWorld();
  await w.reader.prefetch("team_years/2019");
  assert.deepEqual(
    w.calls.map((c) => [c.key, c.init]),
    [
      ["manifest.bin", undefined],
      ["hist/2/team_years/2019.bin", undefined],
    ],
    "the index through the browser's ordinary cache"
  );
  // A current index held by the reader is used as it is.
  await w.reader.read("events/2027");
  const before = w.calls.length;
  await w.reader.prefetch("team_years/2019");
  assert.deepEqual(w.calls.slice(before).map((c) => c.key), ["hist/2/team_years/2019.bin"]);
  // The current and trailing seasons resolve with a current index, as every read does.
  w.advance(61_000);
  await w.reader.prefetch("team_years/2026");
  const index = w.calls.filter((c) => c.key === "manifest.bin");
  assert.deepEqual(index.at(-1).init, { cache: "no-cache" });
});

test("live years are the current year and the trailing year", async () => {
  const w = fakeWorld();
  assert.equal(await w.reader.isLiveYear(CURR), true);
  assert.equal(await w.reader.isLiveYear(TRAILING), true);
  assert.equal(await w.reader.isLiveYear(2025), false);
});

// Each template in the declared list, as a pattern over concrete paths.
function templatePattern(template) {
  const esc = template.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
  return new RegExp(
    "^" +
      esc
        .replace("{year}", "\\d{4}")
        .replace("{event}", "\\d{4}[a-z0-9]+")
        .replace("{team}", "\\d+")
        .replace("{start}", "\\d+") +
      "$"
  );
}

function seasonKind(year) {
  if (year === null) return "yearless";
  if (year === CURR) return "current";
  if (year === TRAILING) return "trailing";
  return "past";
}

// The declared entry a concrete path belongs to, and whether it exists for the
// path's season kind.
function declaredFor(path) {
  for (const file of declared.files) {
    if (templatePattern(file.path).test(path)) {
      const year = yearFromPath(path);
      return { file, exists: seasonKind(year) in file.resolve };
    }
  }
  return null;
}

test("every path a fetcher builds is a declared file that exists for its season kind", () => {
  const built = [paths.teamsAll(), paths.eventsAll(), paths.seasonPart(CURR, START)];
  for (const sort of ["predicted_time", "max_epa", "sum_epa", "diff_epa"]) built.push(paths.upcoming(sort));
  for (const year of [CURR, TRAILING, ...PAST]) {
    built.push(paths.yearEvents(year), paths.event(`${year}casj`));
    built.push(paths.yearTeamYears(year, undefined, CURR), paths.yearTeamYears(year, 100, CURR));
    if (!teamYearIsBuilt(year, CURR)) built.push(paths.teamYear(TEAM, year));
    for (const name of ["holders", "matches", "teams", "teamsFull", "regions"]) built.push(recordsPaths[name](year));
  }
  built.push(paths.team(TEAM), recordsPaths.allTeams(), recordsPaths.allTeamsFull(), TEAM_EVENTS_PATH);
  // The Events order's files of every season, as the page asks for them (pageReads.ts).
  const reader = { followsTeam: true, placeKnown: true };
  for (const year of [CURR, TRAILING, ...PAST, 2011, 2002]) {
    const f = eventsOrderFiles(year, CURR, reader);
    built.push(f.teamEvents.path);
    if (f.places) built.push(f.places.path);
  }
  for (const path of built) {
    const d = declaredFor(path);
    assert.ok(d, `${path} is not in the declared list`);
    assert.ok(d.exists, `${path} is declared but not for its season kind`);
  }
});

test("the first season with a places file is the declared list's first_season", () => {
  const entry = declared.files.find((f) => f.path === "event_places/{year}");
  assert.equal(EVENT_PLACES_FIRST_SEASON, entry.first_season);
  const reader = { followsTeam: false, placeKnown: true };
  assert.equal(eventsOrderFiles(entry.first_season, CURR, reader).places.path, `event_places/${entry.first_season}`);
  assert.equal(eventsOrderFiles(entry.first_season - 1, CURR, reader).places, null);
  // Both files of another season are at fixed addresses (their own key), never the index.
  for (const path of [`event_places/${TRAILING}`, `team_to_events/${TRAILING}`, "team_to_events/2019"]) {
    assert.deepEqual(resolvePath(path, null, null, { bucketUrl: BUCKET, currYear: CURR, yearFromPath }), {
      kind: "url",
      url: `${BUCKET}/${path}.bin`,
    });
  }
  // The current season's team_to_events (no year) resolves through the index.
  assert.deepEqual(resolvePath(TEAM_EVENTS_PATH, null, null, { bucketUrl: BUCKET, currYear: CURR, yearFromPath }), {
    kind: "missing",
  });
});

test("the top-100 file is read for every season", () => {
  assert.equal(paths.yearTeamYears(CURR, 100, CURR), "team_years/2027.limit=100.metric=epa");
  assert.equal(paths.yearTeamYears(TRAILING, 100, CURR), "team_years/2026.limit=100.metric=epa");
  assert.equal(paths.yearTeamYears(2019, 100, CURR), "team_years/2019.limit=100.metric=epa");
  assert.equal(paths.yearTeamYears(CURR, undefined, CURR), "team_years/2027");
  assert.equal(paths.yearTeamYears(2019, undefined, CURR), "team_years/2019");
});

test("season part and sheet index paths are declared", () => {
  for (const start of declared.team_part_starts) {
    const part = paths.seasonPart(CURR, start);
    assert.equal(part, `team_years/2027.part=${start}`);
    assert.ok(declaredFor(part)?.exists, part);
  }
  for (const year of [CURR, TRAILING, ...PAST]) {
    const sheet = paths.iconSheetIndex(year, START);
    assert.equal(sheet, `icon_sheets/${year}/${START}`);
    assert.ok(declaredFor(sheet)?.exists, sheet);
  }
});

test("a team's team figures part is a declared file of the live seasons, by its team's part", () => {
  for (const start of declared.team_part_starts) {
    const team = start === 0 ? 254 : start + 1;
    const part = teamFiguresPartPath(CURR, team);
    assert.equal(part, `team_figures/2027.part=${teamPartStart(team)}`);
    assert.ok(declaredFor(part)?.exists, part);
  }
  assert.ok(declaredFor(teamFiguresPartPath(TRAILING, TEAM))?.exists);
  // Read through the index (versioned, no live copy).
  assert.equal(addressFor(teamFiguresPartPath(CURR, TEAM), CURR, Date.UTC(2027, 2, 6), null), "index");
});

// The Summary view and the Compare chart: team/{n} with its current season's row from the
// team's team figures part (the season-file design, "Pages").
function figuresWorld({ team, part, partNow } = {}) {
  const calls = [];
  const row2027 = { year: CURR, team: 254, norm_epa: 1800, unitless_epa: 1700, epa_rank: 3, epa_percentile: 0.99, country_epa_rank: 2, country_epa_percentile: 0.99, district_epa_rank: null, district_epa_percentile: null, state_epa_rank: 1, state_epa_percentile: 1, ca_half: "norcal", ca_half_epa_rank: 1, ca_half_epa_percentile: 1 };
  const teamFile = team !== undefined ? team : {
    team: { team: 254, name: "Cheesy Poofs" },
    // Under `left_out` the current season's row keeps only these keys; the earlier ones are whole.
    team_years: [{ year: CURR, team: 254, ca_half: "norcal" }, { year: 2026, team: 254, norm_epa: 1750 }],
  };
  const partFile = part === undefined ? { year: CURR, start: 0, teams: { 254: row2027 } } : part;
  const deps = {
    readTeam: async (freshness) => {
      calls.push(["team/254", freshness]);
      return teamFile ? { status: "ok", data: teamFile } : { status: "missing", path: "team/254" };
    },
    read: async (path, freshness) => {
      calls.push([path, freshness]);
      return partFile ? { status: "ok", data: partFile } : { status: "missing", path, httpStatus: 404 };
    },
    readNow: async (path) => {
      calls.push([`now ${path}`]);
      return partNow ? { status: "ok", data: partNow } : { status: "ok", data: partFile };
    },
  };
  return { calls, deps, row2027 };
}

test("Summary and Compare take the current season's row from the team figures part, both read settled and together", async () => {
  const w = figuresWorld();
  const r = await readTeamWithFigures(254, CURR, w.deps);
  assert.equal(r.status, "ok");
  assert.deepEqual(r.data.team_years, [w.row2027, { year: 2026, team: 254, norm_epa: 1750 }]);
  assert.deepEqual(r.data.team, { team: 254, name: "Cheesy Poofs" });
  const SETTLED = { kind: "given", windows: [] };
  assert.deepEqual(w.calls, [["team/254", SETTLED], ["team_figures/2027.part=0", SETTLED]]);
});

test("a team with no current-season row takes nothing from the part", async () => {
  const team = { team: { team: 254 }, team_years: [{ year: 2026, team: 254, norm_epa: 1750 }] };
  const w = figuresWorld({ team, part: null });
  assert.deepEqual(await readTeamWithFigures(254, CURR, w.deps), { status: "ok", data: team });
});

test("a team figures part that cannot be read is the status line naming it", async () => {
  const w = figuresWorld({ part: null });
  assert.deepEqual(await readTeamWithFigures(254, CURR, w.deps), {
    status: "missing",
    path: "team_figures/2027.part=0",
    httpStatus: 404,
  });
});

test("a part without the team's row is read once more from the network, then is the status line naming it", async () => {
  const empty = { year: CURR, start: 0, teams: {} };
  const found = figuresWorld({ part: empty, partNow: { year: CURR, start: 0, teams: { 254: figuresWorld().row2027 } } });
  const r = await readTeamWithFigures(254, CURR, found.deps);
  assert.equal(r.status, "ok");
  assert.equal(r.data.team_years[0].norm_epa, 1800);
  assert.deepEqual(found.calls.map((c) => c[0]), ["team/254", "team_figures/2027.part=0", "now team_figures/2027.part=0"]);
  const still = figuresWorld({ part: empty });
  assert.deepEqual(await readTeamWithFigures(254, CURR, still.deps), {
    status: "missing",
    path: "team_figures/2027.part=0",
    httpStatus: 200,
  });
  assert.equal(still.calls.filter((c) => c[0].startsWith("now ")).length, 1);
});

test("a team file that cannot be read stays its own status line; stored copies carry the older time", async () => {
  const w = figuresWorld({ team: null });
  assert.deepEqual(await readTeamWithFigures(254, CURR, w.deps), { status: "missing", path: "team/254" });
  const v = figuresWorld();
  v.deps.readTeam = async () => ({ status: "ok", data: { team: {}, team_years: [{ year: CURR }] }, storedAt: 9 });
  v.deps.read = async () => ({ status: "ok", data: { teams: { 254: v.row2027 } }, storedAt: 4 });
  assert.equal((await readTeamWithFigures(254, CURR, v.deps)).storedAt, 4);
});

test("the Summary view and the Compare chart read team/{n} only with its team figures part", () => {
  const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  for (const f of ["pagesContent/team/summaryTabs.tsx", "pagesContent/compare/multiYear.tsx"]) {
    assert.match(src(f), /getTeamWithFigures\(/, f);
    assert.doesNotMatch(src(f), /\bgetTeam\(/, f);
  }
  // Compare shows the status line, never an empty list.
  assert.match(src("pagesContent/compare/multiYear.tsx"), /<DataStatus result=\{failed\} \/>/);
  assert.match(src("api/teamFigures.ts"), /export function getTeamWithFigures[\s\S]*?readTeamWithFigures\(/);
  // The current-season team page reads the part after its content is drawn and painted, from
  // an effect after the draw that shows the current season.
  assert.match(src("api/teamFigures.ts"), /whenContentDrawn\(\(\) =>\s*afterPaint\([\s\S]*?teamFiguresPartPath\(year, team\), teamFreshness\(part\)/);
  assert.match(src("pagesContent/team/main.tsx"), /useEffect\(\(\) => \{\s*if \(currentShown\) readTeamFiguresWhenDrawn\(team, CURR_YEAR\);\s*\}, \[team, currentShown\]\);/);
});

test("the current season's team page is built, not read: no such file is declared", () => {
  assert.equal(teamYearIsBuilt(CURR, CURR), true);
  assert.equal(teamYearIsBuilt(TRAILING, CURR), false);
  const file = declared.files.find((f) => f.path === "team/{team}/{year}");
  assert.equal("current" in file.resolve, false);
});

test("a match absent from its event file is not found", () => {
  const eventData = {
    year: { year: 2026 },
    event: { key: "2026casj" },
    team_events: [],
    matches: [{ key: "2026casj_qm1" }, { key: "2026casj_qm2" }],
    team_matches: [
      { match: "2026casj_qm1", team: 1 },
      { match: "2026casj_qm2", team: 2 },
    ],
  };
  const found = matchFromEvent(eventData, "2026casj_qm2");
  assert.equal(found.status, "ok");
  assert.deepEqual(found.data.match, { key: "2026casj_qm2" });
  assert.deepEqual(found.data.team_matches, [{ match: "2026casj_qm2", team: 2 }]);
  assert.deepEqual(matchFromEvent(eventData, "2026casj_qm9"), { status: "not_found" });
});

test("a team season is not found when the team file has no entry for the year", () => {
  const teamData = { team_years: [{ year: 2024 }, { year: 2026 }] };
  assert.equal(hasTeamYear(teamData, 2026), true);
  assert.equal(hasTeamYear(teamData, 2025), false);
});

test("search, Compare and charts get missing, never `[]`", () => {
  // The line charts' team matches: the read's own result, filtered to the team.
  const missing = { status: "missing", path: "event/2027aaa" };
  assert.equal(teamMatchesOf(missing), missing);
  assert.equal(teamMatchesOf(missing, 254), missing);
  assert.deepEqual(teamMatchesOf({ status: "not_found" }), { status: "not_found" });
  const event = { team_matches: [{ match: "m1", team: 254 }, { match: "m1", team: 604 }] };
  assert.deepEqual(teamMatchesOf({ status: "ok", data: event }, 604), {
    status: "ok",
    data: [{ match: "m1", team: 604 }],
  });
  assert.deepEqual(teamMatchesOf({ status: "ok", data: event }), { status: "ok", data: event.team_matches });
  // A stored copy keeps its time.
  assert.deepEqual(teamMatchesOf({ status: "ok", data: event, storedAt: 5 }, 254), {
    status: "ok",
    data: [{ match: "m1", team: 254 }],
    storedAt: 5,
  });
  // Search and Compare read teams/all and events/all as Fetched; the fetchers of the
  // lists and the charts turn no result into an empty list.
  const src = (f) => readFileSync(new URL(`../src/api/${f}`, import.meta.url), "utf8");
  for (const f of ["header.tsx", "teams.tsx", "event.tsx"]) {
    assert.doesNotMatch(src(f), /:\s*\[\]|\?\?\s*\[\]|\|\|\s*\[\]|return \[\]/, f);
    assert.doesNotMatch(src(f), /Promise<APITeamMatch\[\]>|Promise<APIShort\w+\[\]>/, f);
  }
  assert.doesNotMatch(src("header.tsx"), /getAllTeams|getAllEvents/);
});

test("an event or team the site's list does not hold is not found; a listed one whose file fails is missing", () => {
  const missing = { status: "missing", path: "event/2027nope" };
  const events = { status: "ok", data: [{ key: "2026casj", name: "Silicon Valley Regional" }] };
  const teams = { status: "ok", data: [{ team: 254, name: "The Cheesy Poofs", active: true }] };
  // Absent from events/all: the address names no event.
  assert.deepEqual(unlistedIsNotFound(missing, events, (e) => e.key === "2027nope"), { status: "not_found" });
  // Listed, but its file could not be read: the status line.
  assert.deepEqual(unlistedIsNotFound(missing, events, (e) => e.key === "2026casj"), missing);
  // The list itself could not be read: nothing can be told, so missing.
  assert.deepEqual(
    unlistedIsNotFound(missing, { status: "missing", path: "events/all" }, (e) => e.key === "2027nope"),
    missing
  );
  // A team list holding numbers or strings.
  assert.deepEqual(unlistedIsNotFound(missing, teams, isListedTeam(99999)), { status: "not_found" });
  assert.deepEqual(unlistedIsNotFound(missing, teams, isListedTeam(254)), missing);
  assert.equal(isListedTeam(254)({ team: "254" }), true);
  // A file that was read is never changed.
  const ok = { status: "ok", data: {} };
  assert.equal(unlistedIsNotFound(ok, events, () => false), ok);
});

test("team part starts agree with the declared list", () => {
  assert.deepEqual(TEAM_PART_STARTS, declared.team_part_starts);
  assert.equal(teamPartStart(1678), 1000);
  assert.equal(teamPartStart(254), 0);
  assert.equal(teamPartStart(10500), 10000);
  assert.equal(teamPartStart((1 << 16) | 604), 0, "packed B-team ids use num % 65536");
});

// --- A stale index (a client that answers the index from its own old copy) ---

const OLD_CYCLE = "2027-03-15T09:00:00+00:00";

// A world whose client answers manifest.bin, asked at its plain address, with an older
// index naming `old` addresses for the given paths; the bucket no longer holds them (the
// blob collection deleted them). Asked at a fresh address, the data address gives the
// current index.
function staleWorld(paths, { teamPart = false } = {}) {
  const w = fakeWorld();
  const old = structuredClone(w.manifest);
  old.cycle = OLD_CYCLE;
  for (const p of paths) old.blobs[p] = `v2/${p}.0dd000`;
  if (teamPart) old.team_parts[String(START)] = `v2/manifest/teams/${START}.0dd000`;
  w.clientCopies.set("manifest.bin", zip(old));
  return w;
}

const indexCalls = (w) => w.calls.filter((c) => c.key === "manifest.bin");

test("a file the index names that answers 404 is read again through the index asked at a fresh address", async () => {
  const w = staleWorld(["events/2027", "teams/all"]);
  assert.deepEqual(await w.reader.read("events/2027"), { status: "ok", data: { path: "events/2027" } });
  assert.deepEqual(
    w.calls.map((c) => [c.key, c.init, c.search]),
    [
      ["manifest.bin", { cache: "no-cache" }, undefined],
      ["v2/events/2027.0dd000.bin", undefined, undefined],
      // An address no cache between the page and the data address can hold: the data
      // address answers it with the current index (it ignores the query string, which
      // Cloudflare's cache keys on).
      ["manifest.bin", { cache: "no-cache" }, `?fresh=${1_000_000}`],
      [`${w.manifest.blobs["events/2027"]}.bin`, undefined, undefined],
    ]
  );
  // The fresh index replaces the held one: a later read resolves through it, with no request
  // for the index and no 404 first.
  const before = w.calls.length;
  assert.deepEqual(await w.reader.read("teams/all"), { status: "ok", data: { path: "teams/all" } });
  assert.deepEqual(w.calls.slice(before).map((c) => c.key), [`${w.manifest.blobs["teams/all"]}.bin`]);
  assert.deepEqual(w.foreign, []);
  // The recovered read is handed to the collector, once, with both indexes and addresses;
  // the read through the fresh index after it recovered nothing.
  assert.deepEqual(w.recovered, [
    {
      path: "events/2027",
      stale: { cycle: OLD_CYCLE, from: "network" },
      staleAddress: "v2/events/2027.0dd000.bin",
      fresh: { cycle: w.manifest.cycle, from: "fresh-address" },
      address: `${w.manifest.blobs["events/2027"]}.bin`,
    },
  ]);
});

test("the index read again at a fresh address becomes the index of the minute, and the index's result says how it was read", async () => {
  const w = staleWorld(["events/2027"]);
  await w.reader.read("events/2027");
  const calls = w.calls.length;
  const held = await w.reader.index();
  assert.equal(w.calls.length, calls, "asking within the minute sends nothing");
  assert.equal(held.data.cycle, w.manifest.cycle, "the fresh index, not the stale one");
  assert.deepEqual(held.read, {
    address: `manifest.bin?fresh=${1_000_000}`,
    index: { cycle: w.manifest.cycle, from: "fresh-address" },
    retried: true,
  });
  const plain = fakeWorld();
  await plain.reader.read("events/2027");
  assert.deepEqual((await plain.reader.index()).read, {
    address: "manifest.bin",
    index: { cycle: plain.manifest.cycle, from: "network" },
    retried: false,
  });
});

test("a read that stays missing after the fresh index is not recovered", async () => {
  const w = fakeWorld();
  w.objects.delete(`${w.manifest.blobs["events/2027"]}.bin`);
  assert.equal((await w.reader.read("events/2027")).status, "missing");
  assert.deepEqual(w.recovered, []);
});

test("a team part file that fails with an error status makes no fresh read of the index in a prefetch", async () => {
  // Re-review finding 9: "404, and only 404", the prefetch too.
  const w = fakeWorld();
  w.fail(w.manifest.team_parts[String(START)] + ".bin", 500);
  await w.reader.prefetch(`team/${TEAM}`);
  assert.ok(indexCalls(w).every((c) => c.search === undefined), "no fresh read of the index");
  assert.deepEqual(w.recovered, []);
});

test("a file missing from the fresh index too is missing with what was asked, and the retry is made once per page load", async () => {
  const w = fakeWorld();
  w.objects.delete(`${w.manifest.blobs["events/2027"]}.bin`);
  w.objects.delete(`${w.manifest.blobs["teams/all"]}.bin`);
  assert.deepEqual(await w.reader.read("events/2027"), {
    status: "missing",
    path: "events/2027",
    httpStatus: 404,
    read: {
      address: `${w.manifest.blobs["events/2027"]}.bin`,
      index: { cycle: w.manifest.cycle, from: "fresh-address" },
      retried: true,
    },
  });
  assert.equal(indexCalls(w).length, 2, "the index once at its address, once at a fresh one");
  // A second missing file in the same page load asks for no index again: it resolved
  // through the fresh index already.
  assert.deepEqual(await w.reader.read("teams/all"), {
    status: "missing",
    path: "teams/all",
    httpStatus: 404,
    read: {
      address: `${w.manifest.blobs["teams/all"]}.bin`,
      index: { cycle: w.manifest.cycle, from: "fresh-address" },
      retried: false,
    },
  });
  // Past the index's minute the reader reads the index as usual; a 404 then makes no
  // second fresh read in this page load.
  w.advance(61_000);
  assert.equal((await w.reader.read("events/2027")).read.retried, false);
  assert.deepEqual(
    indexCalls(w).map((c) => c.search),
    [undefined, `?fresh=${1_000_000}`, undefined]
  );
});

test("only a 404 makes the index be read again: an error status or a network failure does not", async () => {
  const w = staleWorld(["events/2027"]);
  w.fail("v2/events/2027.0dd000.bin", 503);
  const r = await w.reader.read("events/2027");
  assert.equal(r.httpStatus, 503);
  assert.deepEqual(r.read, {
    address: "v2/events/2027.0dd000.bin",
    index: { cycle: OLD_CYCLE, from: "network" },
    retried: false,
  });
  w.advance(61_000);
  w.fail("v2/events/2027.0dd000.bin", "network");
  assert.equal((await w.reader.read("events/2027")).httpStatus, null);
  assert.ok(indexCalls(w).every((c) => c.search === undefined), "no fresh read of the index");
});

test("reads that answer 404 at once share one fresh read of the index", async () => {
  const w = staleWorld(["events/2027", "teams/all", "events/all"]);
  const results = await Promise.all(["events/2027", "teams/all", "events/all"].map((p) => w.reader.read(p)));
  assert.deepEqual(results.map((r) => r.status), ["ok", "ok", "ok"]);
  assert.equal(indexCalls(w).filter((c) => c.search).length, 1);
});

test("the fresh read of the index failing leaves the first answer, with the retry said", async () => {
  // The stale index first, then the fresh read fails with an error status.
  const w = staleWorld(["events/2027"]);
  await w.reader.manifest();
  w.fail("manifest.bin", 503);
  assert.deepEqual(await w.reader.read("events/2027"), {
    status: "missing",
    path: "events/2027",
    httpStatus: 404,
    read: { address: "v2/events/2027.0dd000.bin", index: { cycle: OLD_CYCLE, from: "network" }, retried: true },
  });
});

test("a fresh index naming the same address leaves the file missing", async () => {
  // The client's copy and the data address agree; the file is gone (a missing file at the
  // writer): the status line, with the retry said.
  const w = fakeWorld();
  w.objects.delete(VERSIONED_EVENT);
  w.fail(LIVE_EVENT, 404);
  const probe = await w.reader.readProbe(EVENT);
  assert.deepEqual(probe.result, {
    status: "missing",
    path: EVENT,
    httpStatus: 404,
    read: { address: VERSIONED_EVENT, index: { cycle: w.manifest.cycle, from: "fresh-address" }, retried: true },
  });
});

test("a probe whose versioned file answers 404 reads the file the fresh index names", async () => {
  const w = staleWorld([EVENT]);
  w.fail(LIVE_EVENT, 404);
  const probe = await w.reader.readProbe(EVENT);
  assert.deepEqual(undigested(probe.result), { status: "ok", data: { path: EVENT } });
  assert.equal(probe.address, `${BUCKET}/${VERSIONED_EVENT}`);
  assert.deepEqual(
    w.calls.map((c) => c.key + (c.search ?? "")),
    [LIVE_EVENT, "manifest.bin", "v2/event/2027casj.0dd000.bin", `manifest.bin?fresh=${1_000_000}`, VERSIONED_EVENT]
  );
});

test("a team part file the index names that answers 404 is read again through the fresh index", async () => {
  const w = staleWorld([], { teamPart: true });
  assert.deepEqual(await w.reader.read(`team/${TEAM}`), { status: "ok", data: { path: `team/${TEAM}` } });
  assert.deepEqual(
    w.calls.map((c) => c.key + (c.search ?? "")),
    [
      "manifest.bin",
      `v2/manifest/teams/${START}.0dd000.bin`,
      `manifest.bin?fresh=${1_000_000}`,
      `v2/manifest/teams/${START}.0f1e2d.bin`,
      `v2/team/${TEAM}.d4e5f6.bin`,
    ]
  );
  assert.deepEqual(
    w.recovered.map((r) => [r.staleAddress, r.address]),
    [[`v2/manifest/teams/${START}.0dd000.bin`, `v2/team/${TEAM}.d4e5f6.bin`]]
  );
});

test("a past season's prefetch through the browser's copy of an older index reads the file the fresh index names", async () => {
  const w = fakeWorld();
  const old = structuredClone(w.manifest);
  old.cycle = OLD_CYCLE;
  old.hist_epochs = {}; // before 2025 moved to epoch 3; its epoch-2 files are gone
  w.clientCopies.set("manifest.bin", zip(old));
  await w.reader.prefetch("team_years/2025");
  assert.deepEqual(
    w.calls.map((c) => c.key + (c.search ?? "")),
    ["manifest.bin", "hist/2/team_years/2025.bin", `manifest.bin?fresh=${1_000_000}`, "hist/3/team_years/2025.bin"]
  );
  assert.deepEqual(w.bodies.filter((k) => k !== "manifest.bin"), ["hist/3/team_years/2025.bin"]);
  assert.deepEqual(w.recovered, [
    {
      path: "team_years/2025",
      stale: { cycle: OLD_CYCLE, from: "browser-copy" },
      staleAddress: "hist/2/team_years/2025.bin",
      fresh: { cycle: w.manifest.cycle, from: "fresh-address" },
      address: "hist/3/team_years/2025.bin",
    },
  ]);
});

test("a live copy or a fixed address that fails says its address and no index", async () => {
  const w = fakeWorld();
  w.fail(LIVE_EVENT, 404);
  assert.deepEqual(await w.reader.readLive(EVENT), {
    status: "missing",
    path: EVENT,
    httpStatus: 404,
    read: { address: LIVE_EVENT, index: null, retried: false },
  });
  assert.deepEqual((await w.reader.readFixed("home/nothing")).read, {
    address: "home/nothing.bin",
    index: null,
    retried: false,
  });
  assert.equal(indexCalls(w).length, 0);
});

// --- Choice 3: event files' digests and the index read now --------------------------------

const hex12 = (body) => createHash("sha256").update(body).digest("hex").slice(0, 12);

test("an event file read anywhere carries the digest of its bytes; no other file does", async () => {
  const w = fakeWorld();
  const want = hex12(w.objects.get(LIVE_EVENT));
  assert.equal((await w.reader.readLive(EVENT)).digest, want);
  assert.equal((await w.reader.read(EVENT)).digest, want);
  assert.equal((await w.reader.readProbe(EVENT)).result.digest, want);
  assert.equal("digest" in (await w.reader.read(`team_years/2027.part=${START}`)), false);
  assert.equal("digest" in (await w.reader.readFixed("home/live")), false);
});

// The world after a newer publish: the event file and the season figures file at new
// versioned keys whose names end with their digests, named by the current index.
function republished(w) {
  const sf = "season_figures/2027";
  const event = zip({ path: EVENT, publish: 2 });
  const figures = zip({ path: sf, publish: 2 });
  const keys = { [EVENT]: `v2/${EVENT}.${hex12(event)}`, [sf]: `v2/${sf}.${hex12(figures)}` };
  w.objects.set(`${keys[EVENT]}.bin`, event);
  w.objects.set(`${keys[sf]}.bin`, figures);
  w.manifest.blobs = { ...w.manifest.blobs, ...keys };
  w.manifest.cycle = "2027-03-20T17:36:00+00:00";
  w.objects.set("manifest.bin", zip(w.manifest));
  return { keys, digests: { event: hex12(event), figures: hex12(figures) } };
}

test("readCurrent reads one index at an address no cache holds, then the files it names in one stage", async () => {
  const w = fakeWorld();
  await w.reader.manifest(); // the index of the minute, about to be stale
  const { keys, digests } = republished(w);
  const before = w.calls.length;
  const [event, figures] = await w.reader.readCurrent([{ path: EVENT }, { path: "season_figures/2027" }]);
  const asked = w.calls.slice(before).map((c) => c.key + (c.search ?? ""));
  assert.equal(asked.length, 3);
  assert.match(asked[0], /^manifest\.bin\?fresh=\d+$/);
  assert.deepEqual(asked.slice(1).sort(), [`${keys[EVENT]}.bin`, `${keys["season_figures/2027"]}.bin`].sort());
  assert.deepEqual(event.result, { status: "ok", data: { path: EVENT, publish: 2 }, digest: digests.event });
  assert.equal(event.address, `${BUCKET}/${keys[EVENT]}.bin`);
  assert.deepEqual(figures.result, { status: "ok", data: { path: "season_figures/2027", publish: 2 } });
  // The index read now replaced the held one: a read after it resolves through it.
  assert.deepEqual(undigested(await w.reader.read(EVENT)), { status: "ok", data: { path: EVENT, publish: 2 } });
  assert.equal(indexCalls(w).length, 2);
});

test("readCurrent leaves out a file whose copy in hand the index read now names by its digest", async () => {
  const w = fakeWorld();
  const { keys, digests } = republished(w);
  const [event, figures] = await w.reader.readCurrent([
    { path: EVENT, unless: digests.event },
    { path: "season_figures/2027" },
  ]);
  assert.equal(event, null);
  assert.equal(figures.result.status, "ok");
  assert.ok(!w.calls.some((c) => c.key === `${keys[EVENT]}.bin`));
});

test("readCurrent with an index that cannot be read is missing for each file, with its read said", async () => {
  const w = fakeWorld();
  w.offline.add("manifest.bin");
  const [event] = await w.reader.readCurrent([{ path: EVENT }]);
  assert.equal(event.result.status, "missing");
  assert.equal(event.result.read.retried, true);
  assert.equal(event.result.read.index.from, "fresh-address");
});
