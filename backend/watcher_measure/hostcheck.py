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
        "exp_scalar": _digest([fm.exp_scalar(x) for x in xs + wide]),
        "log_scalar": _digest([fm.log_scalar(x) for x in pos]),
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
        out.append(4.0 + 3.0 * j + (5.0 + j) * -fm.log_scalar(1.0 - u) + (2.0 + 0.5 * j) * fm.normal_inv_cdf(v))
    return out


# The page suite's recorded 2024 season list's EPAs (frontend/tests/pages/fixtures/recorded/
# team-years-2024.bin), in whole hundredths: a nearly normal population of two-decimal values
# whose search sorts tied objective values (the review of pull request 209, M3).
TIED_2024_CENTS = (
    3591, 4433, 4399, 3571, 3557, 3718, 3278, 3906, 2798, 4209, 3824, 4419, 4094, 4489, 4159, 4200, 3533, 3224, 4097,
    3479, 3497, 4251, 1618, 3560, 2004, 3176, 3270, 1607, 5171, 3201, 3423, 3254, 3388, 3420, 3467, 4013, 1393, 4759,
    3618, 4722, 3934, 3220, 3248, 4236, 3421, 3212, 3226, 3276, 4197, 5093, 3151, 3535, 1156, 3247, 3597, 4028, 3235,
    3532, 3530, 3580, 3638, 3320, 3154, 3708, 3636, 3469, 3723, 3375, 3607, 1906, 3181, 1028, 3947, 3269, 3175, 4527,
    3376, 3134, 3516, 3254, 4074, 3470, 3358, 3155, 3757, 3708, 3456, 3708, 3625, 4309, 1249, 4762, 3194, 4254, 757,
    3892, 5576, 3885, 3260, 2059, 3887, 3379, 3297, 3226, 3835, 3630, 3498, 3258, 3409, 3792, 3425, 3921, 4030, 3402,
    4201, 5805, 3933, 5363, 4007, 4144, 5128, 3384, 3211, 3437, 3814, 3319, 4591, 3767, 3375, 3254, 5167, 3734, 5259,
    4673, 3174, 4067, 5299, 4203, 3872, 1834, 3241, 3709, 1984, 3880, 1057, 4183, 3341, 4290, 5370, 3430, 3282, 4681,
    3794, 3837, 3716, 3235, 4312, 3420, 2775, 3515, 3367, 1052, 3139, 3214, 4002, 3328, 2229, 4434, 3325, 4193, 3662,
    3416, 4323, 4196, 3319, 3289, 3556, 3777, 3344, 4286, 3516, 3930, 4544, 4229, 1357, 3381, 5025, 3396, 3597, 4646,
    5485, 3443, 1659, 3257, 4068, 3739, 3200, 3282, 3965, 3700, 1215, 3388, 2582, 4269, 2652, 3841, 3780, 3356, 3913,
    3883, 3501, 4763, 3252, 4800, 4260, 3876, 3790, 3699, 3159, 3241, 3325, 4260, 3365, 4394, 3141, 3271, 4692, 825,
    3678, 3311, 3903, 4045, 3532, 3214, 3274, 3439, 3427, 3975, 3947, 3211, 3331, 3284, 4492, 3139, 4510, 3594, 4949,
    3279, 3519, 3902, 4308, 3947, 4240, 3189, 3944, 3732, 4836, 4415, 3654, 3245, 3408, 3615, 4365, 3303, 3934, 3227,
    3173, 3832, 3160, 3471, 1400, 3263, 2364, 248, 1891, 3685, 3410, 3379, 3604, 3666, 4028, 4525, 3525, 3363, 3337,
    3258, 4219, 4366, 3169, 3374, 3964, 3585, 4231, 4139, 3506, 3501, 4923, 4110, 3462, 3500, 3563, 3657, 3518, 1163,
    5426, 4334, 1228, 3139, 3143, 3940, 4140, 3664, 4150, 4413, 1081, 1180, 3272, 4092, 3982, 3335, 3262, 3187, 4201,
    1370, 2189, 4175, 3358, 3585, 4320, 3286, 4177, 3868, 4051, 2459,
)


def tied_seasons() -> List[List[float]]:
    """The 2024 list's EPAs, three larger seasons drawn from them by a fixed permutation, and a
    nearly normal planted season of 1,600 two-decimal EPAs whose search meets two vertices of
    equal value at one of its sorts (found by counting ties over 40 such seasons: the only
    one), so the tie rule decides there."""
    base = [c / 100 for c in TIED_2024_CENTS]
    n = len(base)
    out = [base] + [[base[(i * 7919 + k) % n] for i in range(size)] for k, size in ((1, 1000), (2, 2000), (3, 3000))]
    m = 1600
    out.append([round(20 + 5 * fm.normal_inv_cdf((((i * 7919 + 26) % m) + 0.5) / m), 2) for i in range(m)])
    return out


def library_table(epas: List[float]) -> Dict[str, List[float]]:
    """The table as the release before this one computed it, with the library alone (scipy's
    fit, distribution functions and root finding): to show where its bits depend on the host."""
    from bisect import bisect_left

    from scipy.stats import expon, exponnorm

    desc = sorted(epas, reverse=True)
    total, cutoff = len(desc), int(len(desc) / 10)
    body = exponnorm(*exponnorm.fit(desc))
    tail = expon(*expon.fit(desc[:cutoff])) if cutoff > 0 else None
    fixed = exponnorm(unitless.DISTRIB_K, unitless.DISTRIB_LOC, unitless.DISTRIB_SCALE)
    asc = desc[::-1]

    def norm(epa: float) -> float:
        i = total - bisect_left(asc, epa)
        p = body.cdf(epa)
        if i < cutoff:
            e = 1 - cutoff / total * (1 - tail.cdf(epa))
            f = min(1, 2 * (cutoff - i) / cutoff)
            p = f * e + (1 - f) * p
        return float(unitless.NORM_MEAN + unitless.NORM_SD * fixed.ppf(p))

    quantiles = [asc[((total - 1) * i) // 100] for i in range(101)]
    return {"epa": [float(q) for q in quantiles], "norm": [norm(q) for q in quantiles]}


def planted(library: bool = True) -> List[Dict[str, Any]]:
    out = []
    for name, epas in [(f"planted-{j}", planted_season(j)) for j in range(6)] + [
            (f"tied-{k}", s) for k, s in enumerate(tied_seasons())]:
        table = unitless.norm_epa_table(epas)
        fit = unitless.fit_exponnorm(sorted(epas, reverse=True))
        row = {"name": name, "n": len(epas), "inputs": _digest(epas),
               "table": _digest(table["epa"] + table["norm"]), "fit": [repr(v) for v in fit]}
        if library:
            lib = library_table(epas)
            row["library"] = _digest(lib["epa"] + lib["norm"])
        out.append(row)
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
                library = library_table(epas)
                out[str(year)] = _digest(table["epa"] + table["norm"])
                out[f"{year} library"] = _digest(library["epa"] + library["norm"])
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
    def digest_of(value: Any) -> str:
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]

    out: Dict[str, Any] = {"grid": grid(), "planted": planted()}
    ours = [{k: v for k, v in p.items() if k != "library"} for p in out["planted"]]
    # `core`: what the pipeline computes now, promised the same on every host; `library`: the
    # library's own tables over the same seasons, shown, not promised.
    out["core"] = digest_of([out["grid"], ours])
    out["library"] = digest_of([p["library"] for p in out["planted"]])
    if data is not None:
        out["seasons"] = seasons(data)
        out["seasons_all"] = digest_of({k: v for k, v in out["seasons"].items() if not k.endswith("library")})
        out["seasons_library"] = digest_of({k: v for k, v in out["seasons"].items() if k.endswith("library")})
    out["host"] = host()
    return out


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m watcher_measure.hostcheck")
    ap.add_argument("--data", help="matchday-fetch's folder: production's past seasons too")
    a = ap.parse_args()
    print("HOSTCHECK " + json.dumps(digests(a.data), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
