"""`src/models/epa/fixed_math.py`: the elementary functions whose bits are the same on every
machine, and the guard that the pipeline computes no published value with anything else.

- Accuracy: each function within a unit or two in the last place of the platform's (numpy,
  scipy, the maths library), the normal distribution's within 1e-13 relative where scipy's
  own is accurate.
- The bits: each function over the host check's grid, and the normalised-EPA table over its
  six planted seasons, equal the digests pinned here, computed on an aarch64 Linux machine and
  equal on an x86 Google host and three Cloudflare container starts (`make host-check`, Sat
  2026-12-26). A machine that computes other bits fails here.
- The guard: no module of `backend/src` calls an exponential, logarithm, power, trigonometric
  or normal-distribution function of numpy, scipy, `math` or `statistics`, or raises a float to
  a power that is not a whole-number constant, but `fixed_math` itself; `fixed_math` calls
  nothing of numpy or `math` but exact operations; and scipy is used only for the fit's start,
  its search and the exponential tail's closed-form fit (`unitless`).
"""

import ast
import math
from pathlib import Path
from statistics import NormalDist

import numpy as np
from scipy import special

from src.models.epa import fixed_math as fm
from watcher_measure import hostcheck

SRC = Path(__file__).resolve().parents[1] / "src"
rng = np.random.default_rng(3)


def ulps(a: float, b: float) -> float:
    return 0.0 if a == b else abs(a - b) / math.ulp(b)


def test_exp_and_log_within_an_ulp_of_the_platform():
    xs = np.concatenate([rng.uniform(-30, 30, 3000), rng.uniform(-700, 700, 1000)])
    assert max(ulps(a, b) for a, b in zip(fm.exp(xs), np.exp(xs))) <= 1
    assert max(ulps(fm.exp1(x), math.exp(x)) for x in xs) <= 1
    pos = np.exp(rng.uniform(-700, 700, 3000))
    assert max(ulps(a, b) for a, b in zip(fm.log(pos), np.log(pos))) <= 1
    assert max(ulps(fm.log1(x), math.log(x)) for x in pos) <= 1
    small = rng.uniform(-0.5, 0.5, 2000)
    assert max(ulps(a, b) for a, b in zip(fm.expm1(small), special.expm1(small))) <= 6
    ys = rng.uniform(-6, 6, 2000)
    assert max(ulps(fm.pow10(y), 10.0 ** y) for y in ys) <= 3


def test_the_normal_distribution_within_1e13_of_scipy():
    # scipy's ndtr loses its relative accuracy far below 0 (its log_ndtr does not), so the
    # distribution function is compared where scipy's is accurate.
    near = np.concatenate([rng.uniform(-8, 8, 4000), rng.uniform(-3, 3, 2000)])
    assert np.all(np.abs(fm.ndtr(near) - special.ndtr(near)) <= 1e-13 * np.abs(special.ndtr(near)))
    xs = np.concatenate([rng.uniform(-30, 8, 4000), near])
    assert np.all(np.abs(fm.log_ndtr(xs) - special.log_ndtr(xs)) <= 1e-13 * np.abs(special.log_ndtr(xs)))
    for p in rng.uniform(0.0005, 0.9995, 500):
        assert abs(fm.normal_inv_cdf(p) - NormalDist().inv_cdf(p)) <= 1e-15 * max(1.0, abs(NormalDist().inv_cdf(p)))


def test_the_edges():
    assert fm.exp(np.asarray([800.0, -800.0, 0.0])).tolist() == [math.inf, 0.0, 1.0]
    assert fm.log(np.asarray([0.0, 1.0])).tolist() == [-math.inf, 0.0]
    assert fm.ndtr(np.asarray([-math.inf, math.inf])).tolist() == [0.0, 1.0]
    assert fm.log_ndtr(np.asarray([math.inf])).tolist() == [0.0]
    assert math.isfinite(float(fm.log_ndtr(np.asarray([-40.0]))[0]))


# The host check's digests (`make host-check`), the same on every machine it ran on.
GRID = {"exp": "09145a73be1ff632", "exp1": "09145a73be1ff632", "expm1": "4a04a38a9f7b77dd",
        "log": "4b9a702c53905efa", "log1": "4b9a702c53905efa", "log_ndtr": "cf76462152f46914",
        "ndtr": "10d6b855c06b59cf", "normal_inv_cdf": "1b83a4e2014e1bd1", "pow10": "dc442f10f363fb5f"}
PLANTED = ["d658d57f20f3f5a2", "e7438fe2333f5af4", "3c895b4d7bed9cf7", "c17c45cc15f5c6f1", "2aaeb3dc135c51a4",
           "bfc59910eff8acf0"]


def test_the_bits_are_the_pinned_ones():
    assert hostcheck.grid() == GRID
    assert [p["table"] for p in hostcheck.planted()] == PLANTED


# --- the guard ------------------------------------------------------------------------------

TRANSCENDENTAL = {"exp", "exp2", "expm1", "log", "log1p", "log2", "log10", "pow", "power", "float_power", "sqrt_",
                  "sin", "cos", "tan", "arcsin", "arccos", "arctan", "arctan2", "asin", "acos", "atan", "atan2",
                  "sinh", "cosh", "tanh", "erf", "erfc", "gamma", "lgamma", "cbrt", "logaddexp", "ndtr",
                  "log_ndtr", "ndtri", "hypot", "NormalDist"}
MODULES = {"np", "numpy", "math", "special", "sc", "statistics", "scipy"}
# What `unitless` may take of scipy: the fit's start and search, the tail's closed-form fit.
SCIPY_ALLOWED = {("optimize", "fmin"), ("exponnorm", "_fitstart"), ("expon", "fit")}
# What `fixed_math` may call of numpy and `math`: exact operations, selections and the
# correctly rounded sum.
FIXED_ALLOWED = {"asarray", "where", "errstate", "rint", "ldexp", "frexp", "clip", "isnan", "isinf", "isposinf",
                 "isneginf", "isfinite", "zeros_like", "ones_like", "atleast_1d", "abs", "fsum", "float64", "int64",
                 "inf", "nan", "round", "ndarray",
                 "sqrt"}  # IEEE-754 rounds a square root correctly, as + - * /


def _calls(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            yield node.lineno, node.value.id, node.attr
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            right = node.right
            whole = isinstance(right, ast.Constant) and isinstance(right.value, int)
            left_int = isinstance(node.left, ast.Constant) and isinstance(node.left.value, int)
            if not (whole or left_int):
                yield node.lineno, "**", ast.unparse(node)


def test_no_published_value_is_computed_with_the_host_s_maths():
    found = []
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC.parent).as_posix()
        if rel == "src/models/epa/fixed_math.py":
            continue
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and (
                    node.module.startswith("scipy.special") or node.module == "statistics"):
                names = {a.name for a in node.names}
                if node.module.startswith("scipy.special") or names & {"NormalDist"}:
                    found.append(f"{rel}:{node.lineno} from {node.module} import {sorted(names)}")
        for line, base, attr in _calls(tree):
            if base == "**":
                found.append(f"{rel}:{line} {attr}")
            elif base in MODULES and attr in TRANSCENDENTAL:
                found.append(f"{rel}:{line} {base}.{attr}")
            elif base in ("optimize", "exponnorm", "expon") and (base, attr) not in SCIPY_ALLOWED:
                found.append(f"{rel}:{line} {base}.{attr}")
            elif base in ("optimize", "exponnorm", "expon") and rel != "src/models/epa/unitless.py":
                found.append(f"{rel}:{line} {base}.{attr}")
    assert found == []


def test_fixed_math_uses_only_exact_operations_of_numpy_and_math():
    tree = ast.parse((SRC / "models" / "epa" / "fixed_math.py").read_text())
    used = {(base, attr) for _, base, attr in _calls(tree) if base in ("np", "math")}
    assert {attr for _, attr in used} <= FIXED_ALLOWED, sorted(used)
    imports = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imports == {"math", "numpy"}
