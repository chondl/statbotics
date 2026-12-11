"""Fetch the live index manifest.bin, inflate it, and write it as JSON.

Usage: python3 -I manifest_dump.py OUT.json
"""
import json
import sys
import urllib.request
import zlib

URL = "https://data-statbotics.popcornpenguins.com/manifest.bin"

req = urllib.request.Request(URL, headers={"User-Agent": "delivery-probe/1"})
with urllib.request.urlopen(req) as r:
    raw = r.read()
data = json.loads(zlib.decompress(raw))
with open(sys.argv[1], "w") as f:
    json.dump(data, f, indent=1, sort_keys=True)
blobs = data.get("blobs", {})
print("bytes", len(raw), "schema", data.get("schema"), "cycle", data.get("cycle"),
      "hist_epoch", data.get("hist_epoch"), "trailing", data.get("trailing_year"),
      "blobs", len(blobs), "team_parts", len(data.get("team_parts", {})))
