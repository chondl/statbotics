"""The host check: the bits of every value the pipeline computes with an exponential, a
logarithm, the normal distribution or the normalised-EPA fit, on the machine it runs on, as
digests to compare between machines (`make host-check`: this machine, an x86 Google host and
Cloudflare container starts). Rehearsal-only; nothing is written anywhere.

    python -m watcher_measure.hostcheck [--data DIR]   prints one JSON line

`digests(data)`:

- `grid`: each `fixed_math` function over fixed arguments covering each of its branches;
- `planted`: `unitless.norm_epa_table` over six planted seasons (skewed populations of 600 to
  4,100 EPAs made from exact arithmetic), and the fit's parameters;
- `seasons` (with `data`, matchday-fetch's folder): each past season's table from production's
  stored EPAs (`production/`), as the season figures fill rebuilds it;
- `host`: the machine, its processor's model and whether it has AVX-512 (`avx512f`), and the
  processor features numpy dispatches to.

It imports only `src.models.epa.fixed_math` and `src.models.epa.unitless` unless given `data`,
so the rig can run it on a host whose image holds another release (`make host-check-google`
hands it, with those two modules, to the rehearsal's fill job as one script).
"""

import argparse
import hashlib
import json
import platform
import struct
from typing import Any, Dict, List, Optional

import numpy as np

from src.models.epa import fixed_math as fm
from src.models.epa import unitless


def _digest(values: List[float]) -> str:
    return hashlib.sha256(b"".join(struct.pack("<d", float(v)) for v in values)).hexdigest()[:16]


def grid() -> Dict[str, str]:
    xs = [(i - 5000) * 0.0071 for i in range(10001)]  # -35.5 to 35.5
    wide = [(i - 5000) * 0.1417 for i in range(10001)]  # -708.5 to 708.5
    pos = [2.0 ** ((i - 5000) * 0.2) for i in range(10001)]
    small = [(i - 5000) * 0.0001 for i in range(10001)]
    probs = [(i + 0.5) / 10001 for i in range(10001)]
    return {
        "exp": _digest(fm.exp(np.asarray(xs + wide)).tolist()),
        "log": _digest(fm.log(np.asarray(pos)).tolist()),
        "expm1": _digest(fm.expm1(np.asarray(small + xs)).tolist()),
        "ndtr": _digest(fm.ndtr(np.asarray(xs)).tolist()),
        "log_ndtr": _digest(fm.log_ndtr(np.asarray(xs)).tolist()),
        "exp1": _digest([fm.exp1(x) for x in xs + wide]),
        "log1": _digest([fm.log1(x) for x in pos]),
        "pow10": _digest([fm.pow10(x * 0.2) for x in xs]),
        "normal_inv_cdf": _digest([fm.normal_inv_cdf(p) for p in probs]),
    }


def planted_season(j: int) -> List[float]:
    """A season's EPAs: an exponential tail on a normal body, from evenly spaced
    probabilities, in exact arithmetic and `fixed_math`."""
    n = 600 + 700 * j
    out = []
    for i in range(n):
        u = (i + 0.5) / n
        v = (((i * 7919) % n) + 0.5) / n
        out.append(4.0 + 3.0 * j + (5.0 + j) * -fm.log1(1.0 - u) + (2.0 + 0.5 * j) * fm.normal_inv_cdf(v))
    return out


def planted() -> List[Dict[str, Any]]:
    out = []
    for j in range(6):
        epas = planted_season(j)
        table = unitless.norm_epa_table(epas)
        fit = unitless.fit_exponnorm(sorted(epas, reverse=True))
        out.append({"n": len(epas), "inputs": _digest(epas), "table": _digest(table["epa"] + table["norm"]),
                    "fit": [repr(v) for v in fit]})
    return out


def seasons(data: str) -> Dict[str, str]:
    import os
    import tempfile
    from pathlib import Path

    from src.data.epa import agg
    from src.row_store import rows as rs

    prod = Path(data) / "production"
    manifest = json.loads((prod / "manifest.json").read_text())
    out: Dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="hostcheck-") as base:
        for logical, key in manifest["blobs"].items():
            if logical.startswith("parquet/") and (prod / key).exists():
                dest = Path(base) / logical
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.symlink_to(prod / key)
        for year in sorted(int(y) for y in os.listdir(Path(base) / "parquet") if y.isdigit()):
            if not (Path(base) / "parquet" / str(year) / "year.parquet").exists():
                continue
            objs = rs.objs_from_tables(year, base)
            population = agg.season_population(objs)
            epas = [ty.epa for ty in objs[1].values() if ty.team in population]
            if epas:
                table = unitless.norm_epa_table(epas)
                out[str(year)] = _digest(table["epa"] + table["norm"])
    return out


def host() -> Dict[str, Any]:
    model, avx512 = None, None
    with open("/proc/cpuinfo") as f:  # every host it runs on is Linux
        text = f.read()
    for line in text.splitlines():
        if model is None and line.split(":")[0].strip() in ("model name", "CPU part"):
            model = line.split(":", 1)[1].strip()
        if line.startswith("flags"):
            avx512 = " avx512f " in f" {line.split(':', 1)[1]} "
    from numpy.core._multiarray_umath import __cpu_features__

    return {"machine": platform.machine(), "cpu": model, "avx512f": avx512, "python": platform.python_version(),
            "numpy": np.__version__, "numpy_features": sorted(k for k, v in __cpu_features__.items() if v)}


def digests(data: Optional[str] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {"grid": grid(), "planted": planted()}
    out["core"] = hashlib.sha256(json.dumps([out["grid"], out["planted"]], sort_keys=True).encode()).hexdigest()[:16]
    if data is not None:
        out["seasons"] = seasons(data)
        out["seasons_all"] = hashlib.sha256(json.dumps(out["seasons"], sort_keys=True).encode()).hexdigest()[:16]
    out["host"] = host()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m watcher_measure.hostcheck")
    ap.add_argument("--data", help="matchday-fetch's folder: production's past seasons too")
    a = ap.parse_args()
    print("HOSTCHECK " + json.dumps(digests(a.data), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
