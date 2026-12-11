import json, base64, io, gzip, sys
from PIL import Image
d = json.load(open(sys.argv[1]))
res = {"png_pal": {}, "webp_lossless": {}, "webp_q80": {}}
for m in d:
    if m.get("type") == "avatar" and m.get("details", {}).get("base64Image"):
        im = Image.open(io.BytesIO(base64.b64decode(m["details"]["base64Image"]))).convert("RGBA")
        for name, kw in (("png_pal", None), ("webp_lossless", dict(format="WEBP", lossless=True, method=6)), ("webp_q80", dict(format="WEBP", quality=80, method=6))):
            b = io.BytesIO()
            if kw is None:
                im.quantize(colors=64, method=Image.Quantize.FASTOCTREE).save(b, format="PNG", optimize=True)
            else:
                im.save(b, **kw)
            for t in m["team_keys"]:
                res[name][t[3:]] = base64.b64encode(b.getvalue()).decode()
for name, o in res.items():
    j = json.dumps(o, separators=(",", ":")).encode()
    g = len(gzip.compress(j, 9))
    print(name, "teams", len(o), "json", len(j), "gzip", g, "per team", round(g / len(o)))
