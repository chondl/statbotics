"""The export of the recorded traffic (the match-day rehearsal's design, "The recorded
traffic"): only public API requests, no address, user agent or referrer, the key never
written."""
import gzip
import json
from pathlib import Path

from matchday import traffic

ROUTES = Path(__file__).resolve().parent / "data" / "api_routes.json"
SECRET_IP = "203.0.113.77"
OTHER_IP = "198.51.100.9"
SECRET_UA = "Mozilla/5.0 (X11; Linux) someone@example.com"
SECRET_REFERER = "https://example.com/private/page?user=someone"


def entry(url, *, ip=SECRET_IP, ua=SECRET_UA, t="2026-12-20T10:00:00.000001Z", status=200,
          latency="0.25s"):
    return {
        "timestamp": t,
        "httpRequest": {
            "requestMethod": "GET", "requestUrl": f"https://server.example{url}", "status": status,
            "latency": latency, "remoteIp": ip, "userAgent": ua, "referer": SECRET_REFERER,
            "serverIp": "192.0.2.1", "requestSize": "512", "responseSize": "2048",
        },
        "trace": "projects/p/traces/abc", "insertId": "xyz",
    }


class Done:
    def __init__(self, stdout="", returncode=0):
        self.stdout, self.returncode, self.stderr = stdout, returncode, b""


def export(days):
    counts = traffic.Counts()
    body = traffic.export_lines(days, counts)
    return [json.loads(s) for s in gzip.decompress(body).decode().splitlines()], counts, body


def test_public_templates_are_the_api_routes_file():
    routes = json.loads(ROUTES.read_text())
    public = {r["path"]: tuple(r["query_params"]) for r in routes
              if r["in_schema"] or r["path"] in ("/v3/site/upcoming_matches", "/v3/site/noteworthy_matches/{year}")}
    assert traffic.PUBLIC_TEMPLATES == public


def test_export_keeps_nothing_that_identifies():
    entries = [
        entry("/v3/team_years?year=2026&limit=1000&offset=0&email=someone%40example.com"),
        entry("/v3/match/2026txhou_qm1", t="2026-12-20T10:00:01Z"),
        entry("/v3/site/upcoming_matches?district=ca&limit=20", ip=OTHER_IP, t="2026-12-20T10:00:02Z"),
        entry("//v3/teams/", t="2026-12-20T10:00:03Z"),
        # Not public: the pipeline's paths, the failure check, /info, docs, no route, odd values.
        entry("/v3/data/update_curr_year"), entry("/v3/site/update_curr_year"),
        entry("/v3/data/failures?since=x"), entry("/info"), entry("/docs"), entry("/"),
        entry("/v3/nothing"), entry("/v3/team/someone@example.com"),
        # Not clients: the server's own calls, the rig's, the synthetic test's.
        entry("/v3/team/254", ua="statbotics-pipeline/ecd2c474a1b2"),
        entry("/v3/team/254", ua="statbotics-rig (make ship-check)"),
        entry("/v3/team/254", ua="statbotics-synthetic-test/1"),
    ]
    lines, counts, body = export([entries])
    text = gzip.decompress(body).decode()
    for secret in (SECRET_IP, OTHER_IP, SECRET_UA, "Mozilla", SECRET_REFERER, "example.com", "someone",
                   "192.0.2.1", "traces", "xyz"):
        assert secret not in text
    assert [ln["path"] for ln in lines] == ["/v3/team_years", "/v3/match/2026txhou_qm1",
                                           "/v3/site/upcoming_matches", "//v3/teams/"]
    assert all(set(ln) == {"time", "method", "path", "query", "status", "latency_s", "client"} for ln in lines)
    assert lines[0]["query"] == "year=2026&limit=1000&offset=0"
    assert lines[0]["latency_s"] == 0.25 and lines[0]["status"] == 200
    assert lines[0]["client"] == lines[1]["client"] != lines[2]["client"]
    assert all(len(ln["client"]) == 12 and int(ln["client"], 16) >= 0 for ln in lines)
    assert (counts.kept, counts.not_public, counts.own_calls, counts.params_dropped) == (4, 8, 3, 1)


def test_the_key_lives_only_in_one_export():
    one, _, _ = export([[entry("/v3/team/254")]])
    two, _, _ = export([[entry("/v3/team/254")]])
    assert one[0]["client"] != two[0]["client"]
    assert not any(isinstance(v, bytes) for v in vars(traffic).values())


def test_main_reads_each_day_and_writes_the_object():
    calls = []

    def run(args, **kw):
        calls.append((args, kw))
        if args[3:5] == ["logging", "read"]:
            assert "timestamp>=" in args[5] and 'NOT httpRequest.requestUrl:"/v3/data/"' in args[5]
            day = args[5].split('timestamp>="')[1][:10]
            return Done(json.dumps([entry("/v3/team/254", t=day + "T01:00:00Z")]))
        return Done()

    assert traffic.main(["export", "--project", "p", "--service", "s", "--region", "r", "--bucket", "b",
                         "--first", "2026-12-19", "--last", "2026-12-20"], run=run) == 0
    reads = [c for c in calls if c[0][3:5] == ["logging", "read"]]
    assert len(reads) == 2
    write = calls[-1]
    assert write[0][-1] == "gs://b/traffic/2026-12-19-2026-12-20.jsonl.gz"
    lines = gzip.decompress(write[1]["input"]).decode().splitlines()
    assert [json.loads(s)["time"][:10] for s in lines] == ["2026-12-19", "2026-12-20"]
