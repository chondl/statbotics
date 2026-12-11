"""Serve the exported site as a plain file host would, with the four rewrites for dynamic pages."""
import http.server, os, re, sys

ROOT = sys.argv[1]
RULES = [
    (re.compile(r"^/event/[^/]+$"), "/event/[event_id].html"),
    (re.compile(r"^/match/[^/]+$"), "/match/[match_id].html"),
    (re.compile(r"^/team/[^/]+/[^/]+$"), "/team/[team]/[year].html"),
    (re.compile(r"^/team/[^/]+$"), "/team/[team].html"),
]


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def do_GET(self):
        path = self.path.split("?")[0]
        for rx, target in RULES:
            if rx.match(path):
                self.path = target
                break
        else:
            if path != "/" and "." not in os.path.basename(path) and os.path.exists(ROOT + path + ".html"):
                self.path = path + ".html"
        return super().do_GET()

    def log_message(self, *a):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 8931), H).serve_forever()
