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


def ulps(a: float, b: float) -> float:
    return 0.0 if a == b else abs(a - b) / math.ulp(b)


# Against the host's libraries the bounds leave room for the host's own error (a maths library
# within about half a unit, numpy's vector code within about one, each in its own direction):
# a host held to tighter bounds would fail for its own rounding, not ours. Our own bits are held
# exactly by the pinned digests below. Each test draws from its own generator.


def test_exp_and_log_within_two_ulps_of_the_host_s():
    rng = np.random.default_rng(31)
    xs = np.concatenate([rng.uniform(-30, 30, 3000), rng.uniform(-700, 700, 1000)])
    assert max(ulps(a, b) for a, b in zip(fm.exp(xs), np.exp(xs))) <= 2
    assert max(ulps(fm.exp_scalar(x), math.exp(x)) for x in xs) <= 2
    pos = np.exp(rng.uniform(-700, 700, 3000))
    assert max(ulps(a, b) for a, b in zip(fm.log(pos), np.log(pos))) <= 2
    assert max(ulps(fm.log_scalar(x), math.log(x)) for x in pos) <= 2
    small = rng.uniform(-0.5, 0.5, 2000)
    assert max(ulps(a, b) for a, b in zip(fm.expm1(small), special.expm1(small))) <= 8


def test_pow10_is_correctly_rounded():
    """Exact at whole powers (10 ** 5 is 100000.0), within one unit of the host's `10 ** y`
    elsewhere (the host's is correctly rounded nearly always), and the ends as `10 ** y`."""
    assert [fm.pow10(float(k)) for k in range(-22, 23)] == [10.0 ** k for k in range(-22, 23)]
    assert fm.pow10(5.0) == 100000.0 and fm.pow10(-2.0) == 0.01
    rng = np.random.default_rng(32)
    assert max(ulps(fm.pow10(y), 10.0 ** y) for y in rng.uniform(-6, 6, 2000)) <= 1
    assert fm.pow10(math.inf) == math.inf and fm.pow10(-math.inf) == 0.0
    assert math.isnan(fm.pow10(math.nan))


def test_the_normal_distribution_within_1e13_of_scipy():
    # scipy's ndtr loses its relative accuracy far below 0 (its log_ndtr does not), so the
    # distribution function is compared where scipy's is accurate.
    rng = np.random.default_rng(33)
    near = np.concatenate([rng.uniform(-8, 8, 4000), rng.uniform(-3, 3, 2000)])
    assert np.all(np.abs(fm.ndtr(near) - special.ndtr(near)) <= 1e-13 * np.abs(special.ndtr(near)))
    xs = np.concatenate([rng.uniform(-30, 8, 4000), near])
    assert np.all(np.abs(fm.log_ndtr(xs) - special.log_ndtr(xs)) <= 1e-13 * np.abs(special.log_ndtr(xs)))
    for p in rng.uniform(0.0005, 0.9995, 500):
        assert abs(fm.normal_inv_cdf(p) - NormalDist().inv_cdf(p)) <= 1e-14 * max(1.0, abs(NormalDist().inv_cdf(p)))


def test_the_edges():
    assert fm.exp(np.asarray([800.0, -800.0, 0.0])).tolist() == [math.inf, 0.0, 1.0]
    assert fm.log(np.asarray([0.0, 1.0])).tolist() == [-math.inf, 0.0]
    assert fm.ndtr(np.asarray([-math.inf, math.inf])).tolist() == [0.0, 1.0]
    assert fm.log_ndtr(np.asarray([math.inf])).tolist() == [0.0]
    assert math.isfinite(float(fm.log_ndtr(np.asarray([-40.0]))[0]))


# The host check's digests (`make host-check`), the same on every machine it ran on.
GRID = {"exp": "09145a73be1ff632", "exp_scalar": "09145a73be1ff632", "expm1": "4a04a38a9f7b77dd",
        "log": "4b9a702c53905efa", "log_scalar": "4b9a702c53905efa", "log_ndtr": "cf76462152f46914",
        "ndtr": "10d6b855c06b59cf", "normal_inv_cdf": "1b83a4e2014e1bd1", "pow10": "faae24a3b98f4266"}
PLANTED = ["d658d57f20f3f5a2", "e7438fe2333f5af4", "3c895b4d7bed9cf7", "c17c45cc15f5c6f1", "2aaeb3dc135c51a4",
           "bfc59910eff8acf0",
           # The seasons whose search sorts tied values or whose fit is barely determined.
           "907318fce5ee26bd", "cb1205f236aa6b8a", "43a4fbbf85b3a636", "49263a4785365f39", "b8f5d6fc93775790"]


def test_the_bits_are_the_pinned_ones():
    assert hostcheck.grid() == GRID
    assert [p["table"] for p in hostcheck.planted(library=False)] == PLANTED


# --- the guard ------------------------------------------------------------------------------

# Names of `math`, `numpy` and `statistics` that round by the host or reach compiled code that
# may fuse a multiply-add (BLAS, numpy's interpolation), whatever the alias they are reached by.
REFUSED = {"exp", "exp2", "expm1", "log", "log1p", "log2", "log10", "pow", "power", "float_power", "sin", "cos",
           "tan", "arcsin", "arccos", "arctan", "arctan2", "arcsinh", "arccosh", "arctanh", "asin", "acos", "atan",
           "atan2", "asinh", "acosh", "atanh", "sinh", "cosh", "tanh", "erf", "erfc", "gamma", "lgamma", "cbrt",
           "logaddexp", "logaddexp2", "hypot", "dot", "vdot", "matmul", "inner", "outer", "tensordot", "einsum",
           "interp", "linalg", "polyfit", "polyval", "convolve", "correlate", "NormalDist", "geometric_mean",
           "harmonic_mean", "correlation", "covariance", "linear_regression", "e", "pi"}
TRACKED = ("math", "cmath", "numpy", "scipy", "statistics")
# What `unitless` alone may take of scipy: the fit's start and the tail's closed-form fit.
SCIPY_ALLOWED = {("scipy.stats.exponnorm", "_fitstart"), ("scipy.stats.expon", "fit")}
UNITLESS = "src/models/epa/unitless.py"
# What `fixed_math` may call of numpy and `math`: exact operations, selections and the
# correctly rounded sum.
FIXED_ALLOWED = {"asarray", "where", "errstate", "rint", "ldexp", "frexp", "clip", "isnan", "isinf", "isposinf",
                 "isneginf", "isfinite", "zeros_like", "ones_like", "atleast_1d", "abs", "fsum", "float64", "int64",
                 "inf", "nan", "round", "ndarray",
                 "sqrt"}  # IEEE-754 rounds a square root correctly, as + - * /


def _tracked(module: str) -> bool:
    return module.split(".")[0] in TRACKED


def host_maths(source: str, rel: str) -> list:
    """Each place in `source` that computes with the host's maths: a power (`**`, `**=`,
    builtin `pow`) other than of two whole-number constants, a matrix product (`@`), a refused
    name of a tracked module reached by any alias or imported by name, `cmath`, and anything
    of scipy but `unitless`'s two allowed calls (a distribution's methods, a frozen
    distribution, scipy.special, scipy.optimize)."""
    tree = ast.parse(source)
    alias = {}  # local name -> the module or object it stands for
    found = []

    def flag(node, what):
        found.append(f"{rel}:{node.lineno} {what}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if _tracked(a.name):
                    alias[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
                    if a.name.split(".")[0] == "cmath" or a.name.startswith(("scipy.special", "scipy.optimize")):
                        flag(node, f"import {a.name}")
        elif isinstance(node, ast.ImportFrom) and node.module and _tracked(node.module):
            for a in node.names:
                target = f"{node.module}.{a.name}"
                alias[a.asname or a.name] = target
                if node.module.split(".")[0] == "cmath" or a.name in REFUSED:
                    flag(node, f"from {node.module} import {a.name}")
                elif node.module.startswith("scipy") and not (
                        rel == UNITLESS and target in {m for m, _ in SCIPY_ALLOWED}):
                    flag(node, f"from {node.module} import {a.name}")
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            both = all(isinstance(s, ast.Constant) and type(s.value) is int for s in (node.left, node.right))
            if not both:
                flag(node, ast.unparse(node))
        elif isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Pow):
            flag(node, ast.unparse(node))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.MatMult):
            flag(node, ast.unparse(node))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "pow" and len(node.args) >= 2:
                flag(node, ast.unparse(node))
            elif alias.get(node.func.id, "").startswith("scipy") or alias.get(node.func.id, "").split(".")[-1] in REFUSED:
                if alias.get(node.func.id) in {m for m, _ in SCIPY_ALLOWED} or alias[node.func.id].split(".")[-1] in REFUSED:
                    flag(node, ast.unparse(node))  # a frozen distribution, or a refused name called bare
        elif isinstance(node, ast.Attribute):
            chain, base = [node.attr], node.value
            while isinstance(base, ast.Attribute):
                chain.insert(0, base.attr)
                base = base.value
            if not isinstance(base, ast.Name) or base.id not in alias:
                continue
            module = alias[base.id]
            if any(part in REFUSED for part in chain):
                flag(node, f"{base.id}.{'.'.join(chain)}")
            elif module.startswith("scipy") and not (rel == UNITLESS and (module, chain[0]) in SCIPY_ALLOWED):
                flag(node, f"{base.id}.{'.'.join(chain)}")
    return sorted(set(found))


# Each must be found: the line this change removed, and every other way a new one would arrive.
MUST_FAIL = [
    "def f(k, d):\n    return 1 / (1 + 10 ** (k * d))",
    "def f(x):\n    return x ** 2",
    "def f(x):\n    return x ** 0.5",
    "def f(x, y):\n    return x ** y",
    "def f(x):\n    x **= 0.5\n    return x",
    "def f(x):\n    return pow(x, 0.5)",
    "from math import exp\ndef f(x):\n    return exp(x)",
    "from numpy import exp",
    "import math as m\ndef f(x):\n    return m.log(x)",
    "import numpy as xp\ndef f(x):\n    return xp.exp(x)",
    "from scipy.stats import norm\ndef f(x):\n    return norm.cdf(x)",
    "from scipy.stats import exponnorm\nd = exponnorm(1.6, -0.3, 0.2)",
    "import numpy as np\ndef f(a, b):\n    return np.dot(a, b)",
    "def f(a, b):\n    return a @ b",
    "import numpy as np\ndef f(x, a, b):\n    return np.interp(x, a, b)",
    "import numpy as np\ndef f(a):\n    return np.linalg.norm(a)",
    "import cmath",
    "from statistics import NormalDist",
    "import statistics\ndef f(a):\n    return statistics.geometric_mean(a)",
    "import numpy as np\ndef f(a):\n    return np.arctanh(a)",
    "from scipy import optimize\ndef f(g, x):\n    return optimize.fmin(g, x)",
    "import scipy.special as sc\ndef f(x):\n    return sc.ndtr(x)",
]


def test_the_guard_finds_each_way_of_computing_with_the_host_s_maths():
    for source in MUST_FAIL:
        assert host_maths(source, "src/models/epa/main.py"), source
    # A distribution's other methods, and its allowed ones outside `unitless`, too.
    assert host_maths("from scipy.stats import expon\ndef f(x):\n    return expon.cdf(x)", UNITLESS)
    assert host_maths("from scipy.stats import expon\ndef f(x):\n    return expon.fit(x)", "src/site/x.py")
    # What stays allowed: two whole-number constants, exact statistics, unitless's two calls.
    clean = ("import math\nimport statistics\nfrom scipy.stats import expon, exponnorm\nA = 2 ** 62\n"
             "def f(x, d):\n    return math.fsum(x) + statistics.mean(x) + math.sqrt(d * d)\n"
             "def g(d):\n    return expon.fit(d), exponnorm._fitstart(d)\n")
    assert host_maths(clean, UNITLESS) == []


def test_no_published_value_is_computed_with_the_host_s_maths():
    found = []
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC.parent).as_posix()
        if rel == "src/models/epa/fixed_math.py":
            continue
        found += host_maths(path.read_text(), rel)
    assert found == []


def test_fixed_math_uses_only_exact_operations_of_numpy_and_math():
    tree = ast.parse((SRC / "models" / "epa" / "fixed_math.py").read_text())
    used = {(n.value.id, n.attr) for n in ast.walk(tree)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ("np", "math")}
    assert {attr for _, attr in used} <= FIXED_ALLOWED, sorted(used)
    imports = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imports == {"math", "numpy"}
    # `decimal` (pow10): its arithmetic is on integers, by the decimal specification, the same
    # on every machine.
    assert {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} <= {"typing", "decimal"}
    # No power at all: every one is written as products.
    assert not [n for n in ast.walk(tree) if isinstance(n, (ast.BinOp, ast.AugAssign)) and isinstance(n.op, ast.Pow)]
