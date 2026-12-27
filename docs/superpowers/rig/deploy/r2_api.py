#!/usr/bin/env python3
"""The rig's client for Cloudflare R2, through Cloudflare's object interface (interfaces 2).

It authenticates with the Cloudflare token the ship already holds
(`POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, account `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`);
each missing variable fails naming it. Standard library only.

    python3 r2_api.py --probe BUCKET          # put, read, list and delete calibration/probe.json,
                                              # printing each answer's status and headers
    python3 r2_api.py --ensure-bucket BUCKET  # create the bucket if absent; prints exists or created
    python3 r2_api.py --derived-key id|secret # one half of the R2 S3 key derived from the token,
                                              # written to standard output with no newline, for
                                              # a pipe into Google's secret store only
    python3 r2_api.py --calibrate-conditional BUCKET --out DIR
                                              # the calibration of conditional PUTs (If-Match,
                                              # If-None-Match: *) through R2's S3 interface on
                                              # calibration/conditional-probe.json, each answer kept
                                              # in DIR; exit 1 unless honoured (`make
                                              # r2-conditional-calibration`)

The R2 S3 key derived from the token: its access key id is the token's id (token verify), its
secret the SHA-256 of the token's value (Cloudflare's R2 documentation, "Authentication"). It
reaches every R2 bucket of the account. Seen Tue 2026-12-22: the key production's pipeline holds
is exactly this pair, and the pair put, read back and deleted an object in a bucket of the
account. The secret is derived in memory only, for signing, and never printed or written (but
by `--derived-key secret`, whose output is piped into Google's secret store).

Conditional writes go through R2's S3 interface, signed with the derived key: Cloudflare's v4
object interface ignores If-Match and If-None-Match (seen Thu 2026-12-24,
testdata/r2/conditional-*.json: a stale If-Match and If-None-Match: * over an existing object
both answered 200 and wrote); the S3 interface refuses a PUT whose condition does not hold with
412 and writes nothing (seen Thu 2026-12-24, testdata/r2/s3-conditional-*.json). The ETag a
conditional write is made over is read at the S3 interface too (`get_tagged`, a signed GET): the
v4 GET answers a JSON object of 51 bytes or more with a weak ETag, W/"<MD5>", which the S3
interface refuses as If-Match (seen Sat 2026-12-26, testdata/r2/object-get-weak-etag.json; one of
29 bytes and every application/octet-stream object kept the strong one).

Calls (Cloudflare's v4 interface, seen in testdata/r2/ on Mon 12-14):
GET/PUT/DELETE  /accounts/{a}/r2/buckets/{b}/objects/{key, percent-encoded}
GET             /accounts/{a}/r2/buckets/{b}/objects?prefix=…&per_page=…&cursor=…
GET, POST       /accounts/{a}/r2/buckets/{b}, /accounts/{a}/r2/buckets
GET             /user/tokens/verify (testdata/r2/token-verify.json)
R2's S3 interface (path style, region `auto`, Signature Version 4):
PUT             https://{a}.r2.cloudflarestorage.com/{b}/{key} with If-Match or If-None-Match: *
GET             https://{a}.r2.cloudflarestorage.com/{b}/{key} (the ETag a conditional write is made over)
"""
import argparse
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime

API = "https://api.cloudflare.com/client/v4"
# R2's S3 interface for the account (Cloudflare's R2 "S3 API compatibility" page: the endpoint
# and the region `auto`, read Thu 2026-12-24). Tests point `s3` at a local fake.
S3_ENDPOINT = "https://{account}.r2.cloudflarestorage.com"
S3_REGION = "auto"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
USER_AGENT = "statbotics-rig/1 (r2_api)"
PER_PAGE = 1000
PROBE_KEY = "calibration/probe.json"
ABSENT_KEY = 10007  # Cloudflare's error code for "The specified key does not exist."
# A call that gets no answer or a passing fault is tried again, TRIES requests in all.
TRIES = 3
WAITS_S = (2.0, 5.0)
RETRY_STATUSES = (429, 500, 502, 503, 504)


class R2Error(Exception):
    """Cloudflare answered something other than success."""


class Conflict(Exception):
    """A conditional put's condition did not hold: another writer changed the object since it
    was read (or made it first). Nothing was written."""


def _s3_code(body):
    """The `<Code>` of an S3 error answer, or the answer's first 200 bytes when it has none."""
    text = body.decode("utf-8", "replace")
    if "<Code>" in text and "</Code>" in text:
        return text.split("<Code>", 1)[1].split("</Code>", 1)[0]
    return repr(text[:200])


def need(name):
    """The value of a required environment variable; exits naming it when unset or empty."""
    if name not in os.environ or not os.environ[name]:
        sys.exit(f"r2_api: {name} is not set")
    return os.environ[name]


def from_environment(bucket, api=API, s3=None):
    return R2Api(bucket, need(TOKEN_VAR), need(ACCOUNT_VAR), api=api, s3=s3)


class R2Api:
    def __init__(self, bucket, token, account, opener=urllib.request.urlopen, timeout_s=30, api=API, s3=None):
        self.bucket = bucket
        self.token = token
        self.account = account
        self.opener = opener
        self.timeout_s = timeout_s
        self.api = api.rstrip("/")
        self.s3 = (s3 or S3_ENDPOINT.format(account=account)).rstrip("/")
        self.now = time.time  # the signature's date
        self._key_id = None  # the derived key's id, asked of token verify once
        self.per_page = PER_PAGE
        self.waits = WAITS_S
        self.sleep = time.sleep
        self.say = lambda line: print(line, file=sys.stderr)

    # ------------------------------------------------------------------ plumbing
    def _url(self, path, query=None):
        url = f"{self.api}/accounts/{self.account}/r2/buckets{path}"
        return url + ("?" + urllib.parse.urlencode(query) if query else "")

    def _object_url(self, key):
        return self._url(f"/{self.bucket}/objects/" + urllib.parse.quote(key, safe=""))

    def call(self, method, url, data=None, content_type=None):
        """(status, headers, body) of one request; raises urllib.error.HTTPError on 4xx/5xx.

        A passing fault (no answer, a timeout, 429 or a 5xx) is tried again after
        `self.waits` (TRIES requests in all), then raised: every call here reads, or writes
        or deletes a whole object, so repeating one is safe."""
        for attempt in range(TRIES):
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header("Authorization", f"Bearer {self.token}")
            req.add_header("User-Agent", USER_AGENT)
            if content_type:
                req.add_header("Content-Type", content_type)
            last = attempt + 1 == TRIES
            try:
                with self.opener(req, timeout=self.timeout_s) as resp:
                    return resp.status, dict(resp.headers.items()), resp.read()
            except urllib.error.HTTPError as e:
                if e.code not in RETRY_STATUSES or last:
                    raise
                self.say(f"r2_api: {method} answered {e.code}; try {attempt + 2} of {TRIES}")
            except (urllib.error.URLError, OSError) as e:
                if last:
                    raise
                self.say(f"r2_api: {method} got no answer ({getattr(e, 'reason', e)}); try {attempt + 2} of {TRIES}")
            self.sleep(self.waits[min(attempt, len(self.waits) - 1)])
        raise R2Error(f"{method} {url}: no answer after {TRIES} tries")

    @staticmethod
    def _result(body, what):
        answer = json.loads(body)
        if not answer.get("success"):
            raise R2Error(f"{what}: Cloudflare answered {answer.get('errors')}")
        return answer

    # ------------------------------------------------------------------ objects
    def get(self, key):
        """The object's bytes, or None when it does not exist.

        Only a 404 with error code 10007 (testdata/r2/object-absent.json) means the object does
        not exist; any other 404, such as an absent bucket (code 10006), raises R2Error with
        Cloudflare's errors, and every other refusal raises its HTTPError."""
        got = self._get_object(key)
        return None if got is None else got[2]

    def _get_object(self, key):
        """(status, headers, body) of the object's GET, or None for the absent key's 404."""
        try:
            return self.call("GET", self._object_url(key))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            body = e.read()
            try:
                errors = json.loads(body).get("errors") or []
            except ValueError:
                raise R2Error(f"get {key}: Cloudflare answered 404 with {body[:200]!r}") from None
            if [x.get("code") for x in errors] == [ABSENT_KEY]:
                return None
            raise R2Error(f"get {key}: Cloudflare answered 404 with {errors}") from None

    def put(self, key, data, content_type="application/json"):
        self._result(self.call("PUT", self._object_url(key), data, content_type)[2], f"put {key}")

    def get_tagged(self, key):
        """(bytes, ETag) of the object, the ETag quoted as R2's S3 interface gives it, or None
        when it does not exist (S3's 404 NoSuchKey). Read at the S3 interface, the one that
        compares a conditional write's ETag: Cloudflare's v4 GET answers a JSON object of 51
        bytes or more with a weak ETag, W/"…", which the S3 interface refuses as If-Match (seen
        Sat 2026-12-26, testdata/r2/object-get-weak-etag.json). A passing fault (no answer, 429
        or a 5xx) is tried again as a conditional write is (`_s3_put`), then raises R2Error."""
        got = self.get_written(key)
        return None if got is None else got[:2]

    def get_written(self, key):
        """(bytes, ETag, written) as `get_tagged`, `written` the object's Last-Modified (the wall
        time of its last write, to the second; SEEN Sun 2026-12-27,
        testdata/r2/s3-get-last-modified.json): a write of the same bytes changes it, not the
        ETag."""
        for attempt in range(TRIES):
            req = self._s3_request("GET", key, None, {})
            last = attempt + 1 == TRIES
            try:
                with self.opener(req, timeout=self.timeout_s) as resp:
                    body = resp.read()
                    headers = {k.lower(): v for k, v in resp.headers.items()}
                    etag, modified = headers.get("etag"), headers.get("last-modified")
                    if not etag or not modified:
                        raise R2Error(f"get {key}: R2's S3 interface answered with no ETag or no Last-Modified")
                    return body, '"' + etag.strip('"') + '"', parsedate_to_datetime(modified)
            except urllib.error.HTTPError as e:
                code = _s3_code(e.read())
                if e.code == 404 and code == "NoSuchKey":
                    return None
                if e.code not in RETRY_STATUSES or last:
                    raise R2Error(f"get {key}: R2's S3 interface answered {e.code} {code}") from None
                self.say(f"r2_api: GET {key} answered {e.code} at R2's S3 interface; try {attempt + 2} of {TRIES}")
            except (urllib.error.URLError, OSError) as e:
                if last:
                    raise R2Error(f"get {key}: no answer from R2's S3 interface after {TRIES} tries"
                                  f" ({getattr(e, 'reason', e)})") from None
                self.say(f"r2_api: GET {key} got no answer from R2's S3 interface ({getattr(e, 'reason', e)});"
                         f" try {attempt + 2} of {TRIES}")
            self.sleep(self.waits[min(attempt, len(self.waits) - 1)])
        raise R2Error(f"get {key}: no answer from R2's S3 interface after {TRIES} tries")

    def put_conditional(self, key, data, etag, content_type="application/json"):
        """Write the object only if it is still as read: over `etag` (If-Match), or, with
        `etag` None, only while it does not exist (If-None-Match: *). Answers the new ETag,
        quoted. Sent through R2's S3 interface, which honours both conditions (seen,
        testdata/r2/s3-conditional-*.json); Cloudflare's v4 object interface ignores them. A
        condition that fails (412, or 409 for a conditional write that met another at the same
        moment) is `Conflict` and changes nothing; it is not tried again (the next read
        decides)."""
        status, headers, _ = self._s3_put(key, data, content_type,
                                          {"If-None-Match": "*"} if etag is None else {"If-Match": etag},
                                          conflict=True)
        got = {k.lower(): v for k, v in headers.items()}.get("etag")
        if not got:
            raise R2Error(f"put {key}: R2's S3 interface answered {status} with no ETag")
        return '"' + got.strip('"') + '"'

    # ------------------------------------------------------------------ R2's S3 interface
    def _key_pair(self):
        """(id, secret) of the derived key; the secret is computed here, in memory, each call."""
        if self._key_id is None:
            self._key_id = self.derived_key("id")
        return self._key_id, self.derived_key("secret")

    def _s3_url(self, key):
        return f"{self.s3}/{self.bucket}/" + urllib.parse.quote(key, safe="/")

    def _s3_request(self, method, key, data, headers):
        """One request to R2's S3 interface signed with the derived key (AWS Signature Version
        4, path style, region S3_REGION); every header given is signed."""
        url = self._s3_url(key)
        parts = urllib.parse.urlsplit(url)
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(self.now()))
        day = stamp[:8]
        payload = hashlib.sha256(data or b"").hexdigest()
        signed = {"host": parts.netloc, "x-amz-content-sha256": payload, "x-amz-date": stamp}
        signed.update({k.lower(): v.strip() for k, v in headers.items()})
        names = sorted(signed)
        canonical = "\n".join([method, parts.path, "", "".join(f"{n}:{signed[n]}\n" for n in names),
                               ";".join(names), payload])
        scope = f"{day}/{S3_REGION}/s3/aws4_request"
        to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
        key_id, secret = self._key_pair()
        k = ("AWS4" + secret).encode()
        for part in (day, S3_REGION, "s3", "aws4_request"):
            k = hmac.new(k, part.encode(), hashlib.sha256).digest()
        signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
        req = urllib.request.Request(url, data=data, method=method)
        for n in names:
            if n != "host":
                req.add_header(n, signed[n])
        req.add_header("Authorization", f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, "
                                        f"SignedHeaders={';'.join(names)}, Signature={signature}")
        req.add_header("User-Agent", USER_AGENT)
        return req

    def _s3_put(self, key, data, content_type, conditions, conflict):
        """(status, headers, body) of a signed PUT with `conditions`. With `conflict`, a 409 or
        412 is `Conflict` and is never tried again (the caller's next read decides); a passing
        fault (no answer, a time-out, 429 or a 5xx) is tried again after `self.waits`, each try
        signed anew, TRIES requests in all, then raises R2Error naming it; any other refusal
        raises R2Error with S3's error code (no value of the key is in it). A try that wrote and
        whose answer was lost meets its own write at the next try: its condition no longer holds,
        so it is `Conflict`, and the caller reads again (the judging starts) or fails its step
        with nothing lost (the switch record: the next ship reads the record as written)."""
        for attempt in range(TRIES):
            req = self._s3_request("PUT", key, data, {"Content-Type": content_type, **conditions})
            last = attempt + 1 == TRIES
            try:
                with self.opener(req, timeout=self.timeout_s) as resp:
                    return resp.status, dict(resp.headers.items()), resp.read()
            except urllib.error.HTTPError as e:
                if conflict and e.code in (409, 412):
                    raise Conflict(f"put {key}: the object is not as read ({e.code})") from None
                if e.code not in RETRY_STATUSES or last:
                    raise R2Error(f"put {key}: R2's S3 interface answered {e.code} {_s3_code(e.read())}") from None
                self.say(f"r2_api: PUT {key} answered {e.code} at R2's S3 interface; try {attempt + 2} of {TRIES}")
            except (urllib.error.URLError, OSError) as e:
                if last:
                    raise R2Error(f"put {key}: no answer from R2's S3 interface after {TRIES} tries"
                                  f" ({getattr(e, 'reason', e)})") from None
                self.say(f"r2_api: PUT {key} got no answer from R2's S3 interface ({getattr(e, 'reason', e)});"
                         f" try {attempt + 2} of {TRIES}")
            self.sleep(self.waits[min(attempt, len(self.waits) - 1)])
        raise R2Error(f"put {key}: no answer from R2's S3 interface after {TRIES} tries")

    def delete(self, key):
        """Delete the object; one already absent is left absent (as S3's delete does).

        Cloudflare answers a DELETE of an absent key with 200, `success: false` and error code
        10007 (testdata/r2/object-delete-absent.json); any other refusal raises."""
        answer = json.loads(self.call("DELETE", self._object_url(key))[2])
        if not answer.get("success") and [e.get("code") for e in answer.get("errors") or []] == [ABSENT_KEY]:
            return
        self._result(json.dumps(answer), f"delete {key}")

    def list(self, prefix):
        keys, cursor = [], None
        while True:
            query = {"prefix": prefix, "per_page": self.per_page}
            if cursor:
                query["cursor"] = cursor
            answer = self._result(self.call("GET", self._url(f"/{self.bucket}/objects", query))[2],
                                  f"list {prefix}")
            keys += [o["key"] for o in answer["result"]]
            info = answer.get("result_info") or {}
            if not info.get("is_truncated"):
                return keys
            cursor = info["cursor"]

    def put_many(self, items, workers=8):
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(lambda kv: self.put(kv[0], kv[1], "application/octet-stream"), items):
                pass

    # ------------------------------------------------------------------ the derived key
    def derived_key(self, half):
        """One half of the R2 S3 key derived from the token: `id`, the token's id as token
        verify answers it (an inactive token raises R2Error), or `secret`, the SHA-256 of the
        token's value."""
        if half == "secret":
            return hashlib.sha256(self.token.encode()).hexdigest()
        answer = self._result(self.call("GET", f"{self.api}/user/tokens/verify")[2], "token verify")
        if answer["result"]["status"] != "active":
            raise R2Error(f"token verify: the token is {answer['result']['status']}, not active")
        return answer["result"]["id"]

    # ------------------------------------------------------------------ the bucket
    def bucket_exists(self):
        try:
            self._result(self.call("GET", self._url(f"/{self.bucket}"))[2], f"bucket {self.bucket}")
            return True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return False
            raise

    def create_bucket(self):
        """Create the bucket: no public address and no domain (neither is set at creation)."""
        body = json.dumps({"name": self.bucket}).encode()
        self._result(self.call("POST", self._url(""), body, "application/json")[2], f"create {self.bucket}")


def probe(api, out=print):
    """Put, read, list and delete PROBE_KEY; print each answer's status and headers only."""
    steps = [
        ("PUT", api._object_url(PROBE_KEY), json.dumps({"probe": 1}).encode(), "application/json"),
        ("GET", api._object_url(PROBE_KEY), None, None),
        ("GET", api._url(f"/{api.bucket}/objects", {"prefix": "calibration/"}), None, None),
        ("DELETE", api._object_url(PROBE_KEY), None, None),
    ]
    for method, url, data, ctype in steps:
        status, headers, _ = api.call(method, url, data, ctype)
        out(f"{method} {url.split('/r2/buckets', 1)[1]} -> {status}")
        for k in sorted(headers):
            out(f"  {k.lower()}: {headers[k]}")


CONDITIONAL_KEY = "calibration/conditional-probe.json"
# Each conditional PUT of the calibration and the status R2's S3 interface answers it (seen Thu
# 2026-12-24, testdata/r2/s3-conditional-*.json).
CONDITIONAL_CASES = {
    "absent-none-match": 200,     # If-None-Match: * while the object does not exist: written
    "existing-none-match": 412,   # If-None-Match: * over an object that exists: refused, unchanged
    "match-current": 200,         # If-Match with the ETag `get_tagged` read (R2's S3 GET): written
    "match-stale": 412,           # If-Match with an ETag the object no longer has: refused, unchanged
    "match-absent": 412,          # If-Match while the object does not exist: refused, still absent
}
KEPT_HEADERS = ("content-type", "etag", "cache-control")


def _raw_s3_put(api, key, data, headers):
    """(status, headers, body) of one signed S3 PUT with `headers`, a refusal answered as its
    status (the calibration keeps every answer)."""
    req = api._s3_request("PUT", key, data, {"Content-Type": "application/json", **headers})
    try:
        with api.opener(req, timeout=api.timeout_s) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()) if e.headers else {}, e.read()


def _keep(api, out_dir, name, key, status, headers, body):
    """One answer in testdata/r2's form, the account's id replaced by ACCOUNT_ID; the request's
    signature is not kept."""
    host = urllib.parse.urlsplit(api.s3).netloc.replace(api.account, "ACCOUNT_ID")
    path = urllib.parse.urlsplit(api._s3_url(key)).path
    kept = {k.lower(): v for k, v in headers.items() if k.lower() in KEPT_HEADERS}
    rec = {"request": f"PUT https://{host}{path}", "status": status, "headers": kept,
           "body": body.decode("utf-8", "replace")}
    with open(os.path.join(out_dir, f"s3-conditional-{name}.json"), "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
        f.write("\n")


def calibrate_conditional(api, out_dir, out=print):
    """The calibration of conditional writes through R2's S3 interface (the watcher-in-production
    plan, "Outside systems"): on a probe object in `api`'s bucket, a PUT with If-None-Match: *
    while absent, the same over the object, one with If-Match and the ETag R2's S3 GET answered
    (`get_tagged`, as every writer reads), one with that ETag once stale, and one with If-Match
    after the probe is deleted; after each refusal the object is read back unchanged. Each answer
    is kept in `out_dir` (testdata/r2/s3-conditional-<case>.json) and the probe deleted. Answers
    True when every case answered as CONDITIONAL_CASES says and no refused write changed the
    object; the last line printed is the verdict."""
    os.makedirs(out_dir, exist_ok=True)
    key = CONDITIONAL_KEY
    api.delete(key)
    wrong = []

    def case(name, data, headers, unchanged=None):
        status, got_headers, body = _raw_s3_put(api, key, data, headers)
        _keep(api, out_dir, name, key, status, got_headers, body)
        out(f"{name}: PUT with {', '.join(f'{k}: {v}' for k, v in headers.items())} -> {status}")
        if status != CONDITIONAL_CASES[name]:
            wrong.append(f"{name} answered {status}, not {CONDITIONAL_CASES[name]}")
        if unchanged is not None and api.get(key) != unchanged:
            wrong.append(f"{name} changed the object")

    first, second, third = b'{"probe": 1}', b'{"probe": 2}', b'{"probe": 3}'
    case("absent-none-match", first, {"If-None-Match": "*"})
    case("existing-none-match", third, {"If-None-Match": "*"}, unchanged=api.get(key))
    held = api.get_tagged(key)
    if held is None:
        wrong.append("the probe was not written")
        stale = '"0"'
    else:
        stale = held[1]
        case("match-current", second, {"If-Match": stale})
    case("match-stale", third, {"If-Match": stale}, unchanged=api.get(key))
    api.delete(key)
    case("match-absent", third, {"If-Match": stale}, unchanged=None)
    if api.get(key) is not None:
        wrong.append("match-absent wrote the object")
    api.delete(key)
    if wrong:
        out("conditional-writes: NOT honoured: " + "; ".join(wrong))
        return False
    out("conditional-writes: honoured (If-Match and If-None-Match: * refused with 412, nothing written)")
    return True


def ensure_bucket(api, out=print):
    if api.bucket_exists():
        out(f"private-bucket: {api.bucket} exists")
    else:
        api.create_bucket()
        out(f"private-bucket: {api.bucket} created")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--probe", metavar="BUCKET")
    group.add_argument("--ensure-bucket", metavar="BUCKET")
    group.add_argument("--derived-key", choices=("id", "secret"))
    group.add_argument("--calibrate-conditional", metavar="BUCKET")
    ap.add_argument("--out", help="with --calibrate-conditional: where each answer is kept (testdata/r2)")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a local fake
    ap.add_argument("--s3", help=argparse.SUPPRESS)  # R2's S3 interface; tests point it at a local fake
    a = ap.parse_args(argv)
    if a.calibrate_conditional:
        if not a.out:
            ap.error("--calibrate-conditional needs --out")
        if not calibrate_conditional(from_environment(a.calibrate_conditional, a.api, a.s3), a.out):
            sys.exit(1)
    elif a.probe:
        probe(from_environment(a.probe, a.api))
    elif a.derived_key:
        sys.stdout.write(from_environment(None, a.api).derived_key(a.derived_key))
    else:
        ensure_bucket(from_environment(a.ensure_bucket, a.api))


if __name__ == "__main__":
    main()
