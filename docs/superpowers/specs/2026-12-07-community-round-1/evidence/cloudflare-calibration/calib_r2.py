"""Calibration run: R2 bucket on a custom domain, cached, with no Worker. Reads the token from the environment."""
import json, os, sys, time, urllib.request, urllib.error

TOKEN = os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"]
ACC = os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"]
API = "https://api.cloudflare.com/client/v4"
BUCKET = "statbotics-site"
HOST = "r2test-statbotics.popcornpenguins.com"


def call(method, path, body=None, headers=None, raw=False):
    h = {"Authorization": "Bearer " + TOKEN}
    data = None
    if body is not None and not raw:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    elif raw:
        data = body
    if headers:
        h.update(headers)
    req = urllib.request.Request(API + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}


def show(label, st, d):
    print(label, st, d.get("success"), [e.get("message") for e in d.get("errors", [])][:3])


step = sys.argv[1]
st, d = call("GET", "/zones?name=popcornpenguins.com")
zone = d["result"][0]["id"]
if step == "create":
    st, d = call("POST", f"/accounts/{ACC}/r2/buckets", {"name": BUCKET})
    show("bucket", st, d)
    for key, cc in [("calib/noext", "public, max-age=31536000, immutable"), ("calib/short", "public, max-age=60")]:
        st, d = call("PUT", f"/accounts/{ACC}/r2/buckets/{BUCKET}/objects/{key}", b"calibration " + key.encode() + b" " + str(time.time()).encode(), {"Cache-Control": cc, "Content-Type": "application/octet-stream"}, raw=True)
        show("put " + key, st, d)
    st, d = call("POST", f"/accounts/{ACC}/r2/buckets/{BUCKET}/domains/custom", {"domain": HOST, "zoneId": zone, "enabled": True})
    show("domain", st, d)
    print(json.dumps(d.get("result"))[:300])
elif step == "status":
    st, d = call("GET", f"/accounts/{ACC}/r2/buckets/{BUCKET}/domains/custom")
    show("domains", st, d)
    print(json.dumps(d.get("result"))[:600])
elif step == "rulesets":
    st, d = call("GET", f"/zones/{zone}/rulesets")
    show("rulesets", st, d)
    for r in d.get("result") or []:
        print(r.get("phase"), r.get("kind"), r.get("name"), r.get("id")[:6])
    st, d = call("GET", f"/zones/{zone}/rulesets/phases/http_request_cache_settings/entrypoint")
    show("cache entrypoint", st, d)
    print(json.dumps((d.get("result") or {}).get("rules"))[:800])
elif step == "cacherule":
    host = sys.argv[2] if len(sys.argv) > 2 else HOST
    st, d = call("GET", f"/zones/{zone}/rulesets/phases/http_request_cache_settings/entrypoint")
    rule = {"expression": f'(http.host eq "{host}")', "action": "set_cache_settings", "action_parameters": {"cache": True}, "description": f"cache everything on {host}", "enabled": True}
    if st == 200:
        rid = d["result"]["id"]
        st, d = call("POST", f"/zones/{zone}/rulesets/{rid}/rules", rule)
    else:
        st, d = call("PUT", f"/zones/{zone}/rulesets/phases/http_request_cache_settings/entrypoint", {"rules": [rule]})
    show("cache rule", st, d)
elif step == "workers":
    q = """query($acc:String!,$since:Time!){viewer{accounts(filter:{accountTag:$acc}){workersInvocationsAdaptive(limit:100,filter:{datetime_geq:$since}){sum{requests} dimensions{scriptName}}}}}"""
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - int(sys.argv[2]) * 60))
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql", data=json.dumps({"query": q, "variables": {"acc": ACC, "since": since}}).encode(), headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    print(json.dumps(d)[:800])
