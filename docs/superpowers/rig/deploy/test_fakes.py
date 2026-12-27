"""Fakes of the outside systems the rig's scripts and make targets call (interfaces 10).

No test lives here; the test files import these.

- `CloudflareModel`: Cloudflare's R2 object and bucket interface over a dictionary.
- `SentryModel`: Sentry's envelope and cron check-in addresses, recording what arrives,
  with a refusal switch.
- `MirrorModel`: the mirror's `/v3/data/failures` and `/info`, answering what a test sets.
- `opener(model)`: an `urllib.request.urlopen` stand-in over a model, for scripts that take
  an opener; `FakeServices`: the three models behind one local HTTP server, for make targets
  run in a subprocess.
- `fake_bin(dir, name)`: a command (`gcloud`, `wrangler`, `git`, `yarn`, …) that logs its
  arguments and answers from a table.

SEEN, from the real systems:
- Cloudflare R2, testdata/r2/*.json (read-only calibration, Mon 12-14): a bucket's GET answers
  200 with `result.name`, an absent bucket 404 with error code 10006; an object's GET answers
  its bytes with its own content type, an absent object 404 with code 10007 in a JSON body;
  a listing answers `result` as a list of objects with `key` and `result_info` with
  `cursor`, `is_truncated` and `per_page`; every JSON answer carries `success`.
- Cloudflare R2 writes, testdata/r2/ (the second calibration, Tue 12-15, after
  `make private-bucket` created `statbotics-private`): an object PUT answers 200 with
  `result` `{key, size (a string), etag, version, uploaded, storage_class}` (object-put.json);
  a DELETE answers 200 with `result` `{key}` (object-delete.json), and a DELETE of an absent
  key answers 200 too, with `success: false` and error code 10007
  (object-delete-absent.json; found by `make resume-cron` with no pause window); a listing made without
  `per_page` carries no `result_info` (object-list-private.json); the new bucket has its r2.dev
  address disabled and no custom domain (private-domains-*.json). `r2_api.py --probe` saw the
  same statuses, and the server's own client (`make private-bucket-check`, with the server's
  R2 key) put, read and deleted in the bucket.
- The data address refuses Python's default user agent (Sat 12-12).
- Google's `manifest.json` is stored with Content-Encoding: gzip, and `gcloud storage cat`
  writes the stored gzip bytes (Sat 12-26, the writer switch's first ship;
  `google_manifest_cat`). The row store's ledger `state/row_store/main/owed.json` is plain
  JSON there (read the same day).

BELIEVED, from documentation, not yet seen here:
- An object's GET in an absent bucket answers 404 with code 10006, as the bucket's own GET
  does (seen); r2_api.get reads only code 10007 as an absent object.
- A bucket POST answers 200 with the new bucket (Cloudflare's v4 reference; the real POST
  succeeded Tue 12-15, its body was not kept).
- Sentry's envelope endpoint answers 200 with `{"id": …}` and 429 when it refuses;
  its cron check-in answers 202 (Sentry's documentation, read Mon 12-14).
"""
import base64
import gzip
import hashlib
import http.server
import io
import json
import os
import stat
import sys
import threading
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from email.utils import format_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
TESTDATA_R2 = os.path.join(HERE, "testdata", "r2")
# From this size a JSON object's v4 GET carries a weak ETag (seen at 51 bytes and above, not at 29,
# Sat 2026-12-26; the size between is believed).
WEAK_ETAG_FROM_BYTES = 50
TESTDATA_CLOUDFLARE = os.path.join(HERE, "testdata", "cloudflare")


def seen_answer(folder, name):
    with open(os.path.join(folder, name)) as f:
        return json.load(f)


def _json(status, body):
    return status, {"content-type": "application/json; charset=UTF-8"}, json.dumps(body).encode()


def _md5(data):
    return hashlib.md5(data).hexdigest()


def _ok(result, **extra):
    return _json(200, {"errors": [], "messages": [], "result": result, "success": True, **extra})


def _err(status, code, message):
    return _json(status, {"errors": [{"code": code, "message": message}], "messages": [], "result": None,
                          "success": False})


class CloudflareModel:
    """R2 buckets and objects under /client/v4/accounts/{account}/r2/buckets; and, for the
    production watcher's deploy (watcher_deploy.py), a Worker's settings, its deletion, the
    container applications, the zones and token verify.

    The Workers part follows what the rehearsal's watcher steps saw (test_matchday_rig.py's
    FakeCloudflare, SEEN Wed 2026-12-23: the settings PATCH as a multipart `settings` part whose
    `inherit` bindings keep every other binding; the container application list `[{id, name}]`;
    the zones list). SEEN Fri 2026-12-25 (testdata/cloudflare/workers-settings-absent-*.json, a
    read-only GET with the deploy token, for production's starter name while no starter exists
    and for a name no script has): a settings GET of a script that does not exist answers 404,
    `success: false` and the one error code 10007, "This Worker does not exist on your account.";
    the fake answers it from that record. SEEN the same day
    (testdata/cloudflare/containers-applications.json): the applications list answers 200 with
    `result: []` when the account has none."""

    def __init__(self, buckets=None, per_page_cap=None):
        self.buckets = {b: {} for b in (buckets or [])}  # bucket -> key -> (bytes, content type)
        self.requests = []  # (method, path, query, body, headers)
        self.per_page_cap = per_page_cap
        self.fail = {}  # (method, path prefix) -> status, to make a call fail
        self.scripts = {}  # Worker name -> its bindings
        self.applications = []  # container applications, {"id", "name"}
        self.zones = [{"id": "zone1", "name": "popcornpenguins.com"}]
        self.armed = []  # (method, "{script}.{subdomain}/{path}", authorization) at workers.dev
        # When each object was last written, by `clock` (a test sets its own): the S3 GET's
        # Last-Modified (SEEN Sun 2026-12-27, testdata/r2/s3-get-last-modified.json).
        self.clock = lambda: datetime.now(timezone.utc)
        self.written = {}  # (bucket, key) -> datetime

    def _wrote(self, bucket, key):
        self.written[(bucket, key)] = self.clock()

    def _workers(self, method, rest, body, headers):
        """/workers/scripts/{name}[/settings] and /containers/applications[/{id}]."""
        if rest[:2] == ["workers", "scripts"] and len(rest) >= 3:
            name = rest[2]
            if name not in self.scripts:
                seen = seen_answer(TESTDATA_CLOUDFLARE, "workers-settings-absent-starter.json")
                return _json(seen["status"], dict(seen["body"], result=None))
            if method == "DELETE" and len(rest) == 3:
                del self.scripts[name]
                return _ok(None)
            if rest[3:] == ["settings"] and method == "GET":
                return _ok({"bindings": self.scripts[name]})
            if rest[3:] == ["settings"] and method == "PATCH":
                boundary = headers["content-type"].split("boundary=")[1]
                part = body.split(f"--{boundary}".encode())[1].split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
                kept = {b["name"]: b for b in self.scripts[name]}
                self.scripts[name] = [kept[b["name"]] if b["type"] == "inherit" else b
                                      for b in json.loads(part)["bindings"]]
                return _ok({})
        if rest == ["workers", "subdomain"] and method == "GET":
            # SEEN (the rehearsal's starter address, matchday_watcher.starter_address, read in every
            # watcher-cloudflare run): `result.subdomain`, the account's workers.dev subdomain.
            return _ok({"subdomain": "planted-sub"})
        if rest[:2] == ["containers", "applications"]:
            if len(rest) == 2 and method == "GET":
                return _ok(list(self.applications))
            if len(rest) == 3 and method == "DELETE":
                self.applications = [a for a in self.applications if a["id"] != rest[2]]
                return _ok(None)
        return _err(404, 7003, "Could not route")

    def _s3(self, method, bucket, key, body, headers):
        """R2's S3 interface, path style (`/{bucket}/{key}`), conditional PUT only: the rig writes
        nothing else through it.

        SEEN Thu 2026-12-24 (testdata/r2/s3-conditional-*.json, signed with the key derived from
        the token): If-None-Match: * over an existing object, If-Match with an ETag the object no
        longer has, and If-Match while the object does not exist each answer 412 with an XML
        `PreconditionFailed` and write nothing; a PUT whose condition holds answers 200, an empty
        body and the new ETag quoted in its header, the same quoted MD5 the S3 GET answers (the
        v4 GET answers a JSON object of 51 bytes or more with it weak, `W/"<MD5>"`).
        SEEN Fri 2026-12-25 (testdata/r2/s3-get-other-key-id.json, a read-only GET): a request
        signed with a key id that is not the account's answers 401 with an XML `Unauthorized`."""
        if not headers.get("authorization", "").startswith("AWS4-HMAC-SHA256 Credential=planted-token-id/"):
            seen = seen_answer(TESTDATA_R2, "s3-get-other-key-id.json")
            return seen["status"], seen["headers"], seen["body"].encode()
        if method not in ("PUT", "GET") or bucket not in self.buckets:
            return 404, {"content-type": "application/xml"}, b"<Error><Code>NoSuchBucket</Code></Error>"
        objects = self.buckets[bucket]
        held = objects.get(key)
        if method == "GET":
            # SEEN Sat 2026-12-26 (the observations' probes): R2's S3 interface answers an
            # object's GET with its strong ETag, the quoted MD5, whatever its type and size.
            # An absent key's GET is 404 NoSuchKey (seen the same day: get_tagged read None).
            if held is None:
                return 404, {"content-type": "application/xml"}, (
                    b'<?xml version="1.0" encoding="UTF-8"?><Error><Code>NoSuchKey</Code></Error>')
            written = self.written.get((bucket, key), datetime(2026, 1, 1, tzinfo=timezone.utc))
            return 200, {"content-type": held[1], "etag": f'"{_md5(held[0])}"',
                         "last-modified": format_datetime(written, usegmt=True)}, held[0]
        if_match, if_none = headers.get("if-match"), headers.get("if-none-match")
        if (if_match is not None and (held is None or if_match.strip('"') != _md5(held[0]))) or (
            if_none == "*" and held is not None
        ):
            return 412, {"content-type": "application/xml"}, (
                b'<?xml version="1.0" encoding="UTF-8"?><Error><Code>PreconditionFailed</Code><Message>At least one'
                b" of the pre-conditions you specified did not hold.</Message></Error>")
        objects[key] = (body, headers.get("content-type", "application/octet-stream"))
        self._wrote(bucket, key)
        return 200, {"content-type": "text/plain;charset=UTF-8", "etag": f'"{_md5(body)}"'}, b""

    def seed(self, bucket, key, obj):
        """Plant a JSON object as a writer would have stored it (the switch record, the request
        list, a source's failure record)."""
        self.buckets.setdefault(bucket, {})[key] = (json.dumps(obj, sort_keys=True).encode(), "application/json")
        self._wrote(bucket, key)

    def stored(self, bucket, key):
        """The JSON object stored at the key, or None."""
        held = self.buckets[bucket].get(key)
        return None if held is None else json.loads(held[0])

    def handle(self, method, path, query, body, headers):
        self.requests.append((method, path, query, body, headers))
        for (m, prefix), status in self.fail.items():
            if m == method and path.startswith(prefix):
                return _err(status, 10000, "made to fail by the test")
        parts = path.split("/")
        if parts[1] == "workers.dev":
            # A starter's workers.dev address, `/workers.dev/{script}.{subdomain}/{path}`: the
            # deploy's arm, answered as the starter answers it (watcher-starter/src/index.ts, held
            # by watcher-starter/test/arm.test.ts to the contract's `resources.starter.arm`): every
            # request kept in `armed`, 200 {"armed": true}.
            self.armed.append((method, "/".join(parts[2:]), headers.get("authorization")))
            return _json(200, {"armed": True})
        if parts[1:3] != ["client", "v4"]:
            return self._s3(method, parts[1], urllib.parse.unquote("/".join(parts[2:])), body, headers)
        if parts[1:4] == ["client", "v4", "zones"]:
            return _ok([z for z in self.zones if z["name"] == query.get("name", z["name"])])
        if parts[1:5] == ["client", "v4", "user", "tokens"]:  # as testdata/r2/token-verify.json
            return _ok({"id": "planted-token-id", "status": "active"})
        if parts[1:3] == ["client", "v4"] and len(parts) > 5 and parts[3] == "accounts" and parts[5] in ("workers",
                                                                                                    "containers"):
            return self._workers(method, parts[5:], body, headers)
        # ['', 'client', 'v4', 'accounts', A, 'r2', 'buckets', B?, 'objects'?, KEY?]
        if parts[1:3] != ["client", "v4"] or parts[3] != "accounts" or parts[5:7] != ["r2", "buckets"]:
            return _err(404, 7003, "Could not route")
        rest = parts[7:]
        if not rest:
            if method == "POST":
                name = json.loads(body)["name"]
                self.buckets.setdefault(name, {})
                return _ok({"name": name, "location": "WNAM"})
            return _ok({"buckets": [{"name": b} for b in sorted(self.buckets)]})
        bucket = rest[0]
        if bucket not in self.buckets:
            return _err(404, 10006, "The specified bucket does not exist.")
        objects = self.buckets[bucket]
        if len(rest) == 1:
            return _ok({"name": bucket})
        if rest[1] == "objects" and len(rest) == 2:
            prefix = query.get("prefix", "")
            keys = sorted(k for k in objects if k.startswith(prefix))
            per_page = int(query.get("per_page", 1000))
            if self.per_page_cap:
                per_page = min(per_page, self.per_page_cap)
            start = int(query["cursor"]) if "cursor" in query else 0
            page = keys[start:start + per_page]
            more = start + per_page < len(keys)
            info = {"is_truncated": more, "per_page": per_page}
            if more:
                info["cursor"] = str(start + per_page)
            return _ok([{"key": k, "size": len(objects[k][0])} for k in page], result_info=info)
        key = urllib.parse.unquote("/".join(rest[2:]))
        if method == "GET":  # as object-get.json: the ETag header is the quoted MD5 of the bytes
            if key not in objects:
                return _err(404, 10007, "The specified key does not exist.")
            data, ctype = objects[key]
            # SEEN Sat 2026-12-26 (testdata/r2/object-get-weak-etag.json): a JSON object of 51
            # bytes or more is answered with no content-length and a weak ETag, W/"<MD5>", which
            # R2's S3 interface does not take as If-Match (412); one of 29 bytes, and every
            # application/octet-stream object, with the strong one. The size between is believed.
            if ctype.startswith("application/json") and len(data) >= WEAK_ETAG_FROM_BYTES:
                return 200, {"content-type": ctype, "etag": f'W/"{_md5(data)}"'}, data
            return 200, {"content-type": ctype, "etag": f'"{_md5(data)}"'}, data
        if method == "PUT":  # as object-put.json: the size is a string, the ETag the unquoted MD5
            # SEEN Thu 2026-12-24 (testdata/r2/conditional-*.json): the v4 object interface
            # ignores If-Match and If-None-Match, answering 200 and writing whatever they say.
            # Conditional writes go through R2's S3 interface (`_s3`).
            objects[key] = (body, headers.get("content-type", "application/octet-stream"))
            self._wrote(bucket, key)
            return _ok({"key": key, "size": str(len(body)), "etag": _md5(body), "storage_class": "Standard"})
        if method == "DELETE":  # as object-delete.json; an absent key as object-delete-absent.json
            if key not in objects:
                return _json(200, {"errors": [{"code": 10007, "message": "The specified key does not exist."}],
                                   "messages": [], "result": None, "success": False})
            objects.pop(key)
            return _ok({"key": key})
        return _err(405, 10000, "method")


class SentryModel:
    """Envelopes posted to /api/{project}/envelope/ and check-ins at /api/{project}/cron/…

    SEEN (Tue 12-15 07:30 PT, the server's SDK 2.78.0 against the server project): an
    envelope of one `log` item (content_type application/vnd.sentry.items.log+json,
    item_count 1, payload {"version": 2, "items": [{timestamp, level, body, attributes:
    {name: {value, type}}, trace_id}]}) is answered 200 with the body `{}` and no
    X-Sentry-Rate-Limits header, and the line is readable about a minute later.
    SEEN (Tue 12-15 07:38 PT, the rig's sender): a log line without `trace_id` is answered
    200 `{}` all the same, then discarded: stats_v2 counts it log_item outcome invalid,
    reason no_data, and it is never readable (`discarded`). With a trace_id it arrives.
    BELIEVED: an event envelope is answered 200 with {"id": event_id}.
    """

    def __init__(self):
        self.envelopes = []  # (project, [header, item header, payload])
        self.discarded = []  # log lines answered 200 and dropped as Sentry drops them
        self.checkins = []  # (project, slug, key, status)
        self.refuse = None  # an HTTP status to answer instead of accepting
        self.refuse_logs = None  # the same, for envelopes of log lines only

    def handle(self, method, path, query, body, headers):
        if self.refuse:
            return _json(self.refuse, {"detail": "refused by the test"})
        parts = path.strip("/").split("/")
        if parts[0] == "api" and parts[2] == "envelope":
            lines = [json.loads(line) for line in body.decode().split("\n") if line.strip()]
            if lines[1]["type"] == "log":
                if self.refuse_logs:
                    return _json(self.refuse_logs, {"detail": "refused by the test"})
                kept = [l for l in lines[2]["items"] if l.get("trace_id")]
                self.discarded += [l for l in lines[2]["items"] if not l.get("trace_id")]
                if kept:
                    self.envelopes.append((parts[1], [lines[0], lines[1], dict(lines[2], items=kept)]))
                return _json(200, {})
            self.envelopes.append((parts[1], lines))
            return _json(200, {"id": lines[0].get("event_id")})
        if parts[0] == "api" and parts[2] == "cron":
            self.checkins.append((parts[1], parts[3], parts[4], query.get("status")))
            return 202, {}, b""
        return _json(404, {"detail": "no such address"})

    def events(self):
        return [lines[2] for _, lines in self.envelopes if lines[1]["type"] == "event"]

    def logs(self):
        return [line for _, lines in self.envelopes if lines[1]["type"] == "log" for line in lines[2]["items"]]


class MirrorModel:
    """The mirror's failure check and /info."""

    def __init__(self):
        self.failures = (200, {"ok": True, "failing": [], "standing": []})
        self.info = {"FAILURES": {}}
        self.down_for = 0  # answer 502 to this many calls first
        self.requests = []

    def handle(self, method, path, query, body, headers):
        self.requests.append((path, query, headers))
        if self.down_for:
            self.down_for -= 1
            return _json(502, {"detail": "down"})
        if path == "/v3/data/failures":
            status, answer = self.failures
            return _json(status, answer)
        if path == "/info":
            return _json(200, self.info)
        return _json(404, {"detail": "Not Found"})


# ------------------------------------------------------------------- transports
class _Resp(io.BytesIO):
    def __init__(self, status, headers, body):
        super().__init__(body)
        self.status = status
        self.headers = _Headers(headers)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class _Headers(dict):
    def get_all(self, k, default=None):
        return [self[k]] if k in self else default


def opener(model, log=None):
    """An urlopen stand-in that hands every request to `model.handle`."""
    def open_(req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        query = dict(urllib.parse.parse_qsl(url.query))
        headers = {k.lower(): v for k, v in req.header_items()}
        if log is not None:
            log.append((req.get_method(), req.full_url, headers, req.data, timeout))
        status, rh, body = model.handle(req.get_method(), url.path, query, req.data or b"", headers)
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "fake", rh, io.BytesIO(body))
        return _Resp(status, rh, body)
    return open_


class FakeServices:
    """Cloudflare at {url}/client/v4, Sentry at {url}/api/…, the mirror at {url}/v3 and /info."""

    def __init__(self):
        self.cloudflare = CloudflareModel()
        self.sentry = SentryModel()
        self.mirror = MirrorModel()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _serve(self):
                url = urllib.parse.urlsplit(self.path)
                query = dict(urllib.parse.parse_qsl(url.query))
                body = self.rfile.read(int(self.headers.get("content-length") or 0))
                headers = {k.lower(): v for k, v in self.headers.items()}
                path = url.path
                if path.startswith("/client/v4/"):
                    model = outer.cloudflare
                elif path.startswith("/s3/"):  # R2's S3 interface, handed on path style
                    model, path = outer.cloudflare, path[len("/s3"):]
                elif path.startswith("/workers.dev/"):  # a starter's workers.dev address
                    model = outer.cloudflare
                elif url.path.startswith("/api/"):
                    model = outer.sentry
                else:
                    model = outer.mirror
                status, rh, out = model.handle(self.command, path, query, body, headers)
                self.send_response(status)
                for k, v in rh.items():
                    self.send_header(k, v)
                self.send_header("content-length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_PUT = do_POST = do_DELETE = do_PATCH = _serve

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def cf_api(self):
        return self.url + "/client/v4"

    @property
    def s3(self):
        """R2's S3 interface (make's R2_S3, the scripts' --s3)."""
        return self.url + "/s3"

    @property
    def workers_dev(self):
        """A starter's workers.dev address (make's WORKERS_DEV, the scripts' --workers-dev)."""
        return self.url + "/workers.dev/{starter}.{subdomain}"

    def dsn(self, project="1"):
        return f"http://publickey@127.0.0.1:{self.server.server_address[1]}/{project}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


# ------------------------------------------------------------------- commands
FAKE_BIN = r'''#!/usr/bin/env python3
import base64, hashlib, json, os, sys
name = os.path.basename(sys.argv[0])
args = sys.argv[1:]
env = {n: hashlib.sha256(os.environ[n].encode()).hexdigest()
       for n in os.environ.get("FAKE_ENV", "").split(",") if n and n in os.environ}
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"cmd": name, "args": args, "env": env}) + "\n")
with open(os.environ["FAKE_ANSWERS"]) as f:
    answers = json.load(f)
def has(seq, sub):
    return any(seq[i:i + len(sub)] == sub for i in range(len(seq) - len(sub) + 1))
for cmd, pattern, out, code in answers:
    if cmd == name and has(args, pattern):
        if isinstance(out, dict):  # bytes, as answer_bytes gives them
            sys.stdout.buffer.write(base64.b64decode(out["base64"]))
        else:
            sys.stdout.write(out)
        sys.exit(code)
'''


def answer_bytes(data):
    """A fake command's answer of raw bytes (FAKE_BIN writes them as they are)."""
    return {"base64": base64.b64encode(data).decode()}


def google_manifest_cat(index):
    """`gcloud storage cat gs://<bucket>/manifest.json`'s answer for this index: the pipeline
    writes manifest.json gzip-compressed with Content-Encoding: gzip (backend
    src/google/storage.py), and `gcloud storage cat` writes the stored gzip bytes, not the
    JSON (seen Sat 2026-12-26: the writer switch's first ship read 180,765 bytes starting
    1f 8b and failed decoding them as text)."""
    return answer_bytes(gzip.compress(json.dumps(index).encode()))


def fake_bin(directory, name):
    path = os.path.join(directory, name)
    with open(path, "w") as f:
        f.write(FAKE_BIN.replace("#!/usr/bin/env python3", "#!" + sys.executable, 1))
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def read_log(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


WRITER_RECORD_RELEASE = "e933e6c0a1b2c3d4e5f60718293a4b5c6d7e8f90"


def writer_record(writer="tick", step="settled", **fields):
    """A switch record of the contract (backend/tests/data/writer_state_contract.json) for the
    writer switch's tests (unit 2): a settled record holds its writer's facts, a record in
    progress a bound; any field overridden. Plant it with `CloudflareModel.seed`."""
    settled = {"tick": {"index_last_written_by": "tick", "holder": "none", "starter": "absent"},
               "watcher": {"index_last_written_by": "watcher", "holder": "required", "starter": "deployed"}}
    out = {"schema": 1, "writer": writer, "step": step, "index_last_written_by": "tick", "holder": "none",
           "starter": "absent", "release": WRITER_RECORD_RELEASE, "at": "2026-12-26T18:00:00Z",
           "bound_at": None if writer in settled else "2026-12-26T18:30:00Z"}
    out.update(settled.get(writer, {}))
    out.update(fields)
    return out


def recorded(name):
    """One calibration answer of testdata/r2/: (request line, status, headers, body)."""
    with open(os.path.join(TESTDATA_R2, name)) as f:
        rec = json.load(f)
    body = rec["body"]
    if isinstance(body, dict) and "_body_bytes" in body:
        data = b"\0" * body["_body_bytes"]
    else:
        data = json.dumps(body).encode()
    return rec["request"], rec["status"], rec["headers"], data
