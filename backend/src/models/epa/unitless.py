# type: ignore

import math
from bisect import bisect_left
from typing import Callable, Dict, List

import numpy as np
from scipy.stats import expon, exponnorm

from src.models.epa import fixed_math as fm
from src.models.epa.constants import NORM_MEAN, NORM_SD

# The normalised-EPA table of a season: the 101 quantiles of its season teams' EPAs
# ("epa", ascending; equal points are possible) and the normalised EPA at each ("norm").
# The season figures file carries it (src/site/season_figures.py) and pages compute every
# team event's normalised EPA from it as norm_epa_from_table does, then round as r() does;
# the shared vectors tests/data/norm_epa_vectors.json hold both copies to each other.
NormEpaTable = Dict[str, List[float]]


def epa_to_unitless_epa(epa: float, mean: float, sd: float) -> float:
    return NORM_MEAN + NORM_SD * (epa - mean / 3) / sd


# For converting EPA to Norm EPA: the exponentially modified normal distribution with shape
# 1.6, location -0.3 and scale 0.2 (scipy's `exponnorm(1.6, -0.3, 0.2)`), inverted below.
DISTRIB_K, DISTRIB_LOC, DISTRIB_SCALE = 1.6, -0.3, 0.2

# The table's bits are the same on every machine (the tick, the watcher and the nightly pass
# publish and compare its full doubles): every step that rounds differently by host (the
# maths library, numpy's processor-dependent loops, each platform's compiled scipy) is done
# with `fixed_math`, whose functions use IEEE-754 basic operations only, and the Nelder-Mead
# search is our own over Python floats (`nelder_mead`, scipy's step for step with a stated tie
# rule). What stays scipy's is arithmetic alone: the fit's starting point (`_fitstart`: a mean,
# a variance, a square root) and the exponential tail's closed-form fit (a minimum and a mean).
_LOGXMAX = fm.log_scalar(np.finfo(float).max)


def exponnorm_logpdf(x: np.ndarray, k: float) -> np.ndarray:
    """scipy's `exponnorm._logpdf` (standardised x), in fixed maths."""
    inv_k = 1.0 / k
    exparg = inv_k * (0.5 * inv_k - x)
    exparg = exparg + fm.log_ndtr(x - inv_k)
    return exparg - fm.log_scalar(k)


def exponnorm_cdf(x: np.ndarray, k: float) -> np.ndarray:
    """scipy's `exponnorm._cdf` (standardised x), in fixed maths."""
    inv_k = 1.0 / k
    expval = inv_k * (0.5 * inv_k - x)
    logprod = expval + fm.log_ndtr(x - inv_k)
    return fm.ndtr(x) - fm.exp(logprod)


def penalized_nnlf(theta: np.ndarray, data: np.ndarray) -> float:
    """scipy's `rv_continuous._penalized_nnlf` for exponnorm (support the whole line), its
    logarithms in fixed maths and its sums correctly rounded (`math.fsum`)."""
    k, loc, scale = float(theta[0]), float(theta[1]), float(theta[2])
    if not k > 0 or scale <= 0:
        return math.inf
    x = (data - loc) / scale
    logpdf = exponnorm_logpdf(x, k)
    finite = np.isfinite(logpdf)
    n_bad = int(np.count_nonzero(~finite))
    total = fm.fsum(logpdf[finite])
    return (-total + n_bad * _LOGXMAX * 100) + len(data) * fm.log_scalar(scale)


def nelder_mead(f: Callable[[List[float]], float], x0: List[float], xatol: float = 1e-4, fatol: float = 1e-4) -> List[float]:
    """scipy 1.13's `optimize.fmin` (`_minimize_neldermead` with its defaults: no bounds, not
    adaptive, at most 200 iterations and 200 calls a parameter), step for step, over Python
    floats: the same initial simplex, the same reflection, expansion, contractions and shrink
    with the same operations in the same order, the same tests to stop. One rule is stated
    where scipy's is not: the vertices are ordered by value, ties by their place before the
    sort (a stable sort; numpy's `argsort` promises no order for ties and has a separate
    AVX-512 path). A value that is not a number stops the search loudly. As in scipy, a step
    that meets the last allowed call ends where it is (no later update of that step), the
    vertices are sorted, and the search stops."""
    n = len(x0)
    max_calls = max_iter = n * 200
    calls = [0]
    iterations = [1]

    def call(x: List[float]) -> "float | None":
        """The objective at x; None once every allowed call is made."""
        if calls[0] >= max_calls:
            return None
        calls[0] += 1
        v = float(f(list(x)))
        if v != v:
            raise ValueError(f"the objective is not a number at {x}")
        return v

    sim = [list(map(float, x0))]
    for k in range(n):
        y = list(sim[0])
        y[k] = (1 + 0.05) * y[k] if y[k] != 0 else 0.00025
        sim.append(y)
    fsim = [math.inf] * (n + 1)

    def order() -> None:
        ranked = sorted(range(n + 1), key=lambda i: fsim[i])  # stable: ties keep their place
        sim[:] = [sim[i] for i in ranked]
        fsim[:] = [fsim[i] for i in ranked]

    for k in range(n + 1):
        v = call(sim[k])
        if v is None:
            break
        fsim[k] = v
    order()

    def step() -> bool:
        """One iteration; True when the simplex has met both tolerances."""
        if (max(abs(sim[j][i] - sim[0][i]) for j in range(1, n + 1) for i in range(n)) <= xatol
                and max(abs(fsim[0] - fsim[j]) for j in range(1, n + 1)) <= fatol):
            return True
        # numpy's add.reduce over the first axis: the rows added in turn.
        xbar = list(sim[0])
        for j in range(1, n):
            xbar = [a + b for a, b in zip(xbar, sim[j])]
        xbar = [a / n for a in xbar]
        worst = sim[-1]
        xr = [2 * b - w for b, w in zip(xbar, worst)]
        fxr = call(xr)
        if fxr is None:
            return False
        shrink = False
        if fxr < fsim[0]:
            xe = [3 * b - 2 * w for b, w in zip(xbar, worst)]
            fxe = call(xe)
            if fxe is None:
                return False
            if fxe < fxr:
                sim[-1], fsim[-1] = xe, fxe
            else:
                sim[-1], fsim[-1] = xr, fxr
        elif fxr < fsim[-2]:
            sim[-1], fsim[-1] = xr, fxr
        else:
            if fxr < fsim[-1]:
                xc = [1.5 * b - 0.5 * w for b, w in zip(xbar, worst)]
                fxc = call(xc)
                if fxc is None:
                    return False
                if fxc <= fxr:
                    sim[-1], fsim[-1] = xc, fxc
                else:
                    shrink = True
            else:
                xcc = [0.5 * b + 0.5 * w for b, w in zip(xbar, worst)]
                fxcc = call(xcc)
                if fxcc is None:
                    return False
                if fxcc < fsim[-1]:
                    sim[-1], fsim[-1] = xcc, fxcc
                else:
                    shrink = True
            if shrink:
                for j in range(1, n + 1):
                    sim[j] = [s0 + 0.5 * (sj - s0) for s0, sj in zip(sim[0], sim[j])]
                    v = call(sim[j])
                    if v is None:
                        return False
                    fsim[j] = v
        iterations[0] += 1
        return False

    while calls[0] < max_calls and iterations[0] < max_iter:
        if step():
            break
        order()
    return sim[0]


def fit_exponnorm(desc_sorted_epas: List[float]) -> "tuple[float, float, float]":
    """(K, loc, scale): scipy's `exponnorm.fit`, its start (`_fitstart`: a mean, a variance,
    a square root) and its search (`nelder_mead`, scipy's step for step) over
    `penalized_nnlf`. The parameters are a function of the EPAs alone, the same on every
    machine; they are not promised equal to scipy's own fit, whose objective rounds by the
    host (a last-bit difference can turn one of the search's comparisons)."""
    data = np.asarray(desc_sorted_epas, dtype=np.float64)
    x0 = [float(v) for v in exponnorm._fitstart(data)]
    vals = nelder_mead(lambda theta: penalized_nnlf(theta, data), x0)
    if not (vals[0] > 0 and vals[2] > 0):  # scipy's own check after its fit
        raise RuntimeError("the normalised-EPA fit converged outside the distribution's parameters")
    return float(vals[0]), float(vals[1]), float(vals[2])


def distrib_ppf(p: np.ndarray) -> np.ndarray:
    """The inverse of the fixed distribution's function at each probability: the double z at
    which `exponnorm_cdf(z, DISTRIB_K)` reaches p, by bisection between adjacent doubles (the
    lower end unless the upper one's value is nearer p), then z * scale + loc as scipy's
    `ppf` scales it. Its domain is 0 < p < 1; p of 0 or less is -inf and 1 or more +inf, as
    scipy's `ppf` answers at its support's ends (`r()` refuses either, so the cycle stops);
    a probability that is not a number raises (it was 925, a normalised EPA no one would see
    as wrong)."""
    p = np.asarray(p, dtype=np.float64)
    if np.isnan(p).any():
        raise ValueError("a normalised-EPA probability is not a number")
    inside = (p > 0.0) & (p < 1.0)
    ends = np.where(p >= 1.0, np.inf, -np.inf)
    if not inside.all():
        out = ends.copy()
        if inside.any():
            out[inside] = distrib_ppf(p[inside])
        return out
    lo = np.full_like(p, -10.0)
    hi = np.full_like(p, 10.0)
    for _ in range(64):  # widen until every bracket holds its p
        low_bad = exponnorm_cdf(lo, DISTRIB_K) >= p
        high_bad = exponnorm_cdf(hi, DISTRIB_K) < p
        if not (low_bad.any() or high_bad.any()):
            break
        lo = np.where(low_bad, lo * 2.0, lo)
        hi = np.where(high_bad, hi * 2.0, hi)
    else:
        raise ValueError("a probability outside every bracket of the normalised-EPA distribution")
    for _ in range(2200):
        mid = lo + (hi - lo) * 0.5
        done = (mid <= lo) | (mid >= hi)
        if done.all():
            break
        below = exponnorm_cdf(mid, DISTRIB_K) < p
        lo = np.where(~done & below, mid, lo)
        hi = np.where(~done & ~below, mid, hi)
    else:
        raise RuntimeError("the bisection did not reach adjacent doubles")
    nearer_hi = np.abs(exponnorm_cdf(hi, DISTRIB_K) - p) < np.abs(exponnorm_cdf(lo, DISTRIB_K) - p)
    z = np.where(nearer_hi, hi, lo)
    return z * DISTRIB_SCALE + DISTRIB_LOC


def norm_epa_table(year_epas: List[float]) -> NormEpaTable:
    desc_sorted_epas = sorted(year_epas, reverse=True)
    total_N, cutoff_N = len(desc_sorted_epas), int(len(desc_sorted_epas) / 10)
    k, loc, scale = fit_exponnorm(desc_sorted_epas)
    if cutoff_N > 0:
        e_loc, e_scale = expon.fit(desc_sorted_epas[:cutoff_N])

    sorted_epas = desc_sorted_epas[::-1]
    # get quantiles of year_epas, and linearly interpolate between norm_epas
    quantiles = [sorted_epas[((total_N - 1) * i) // 100] for i in range(101)]
    q = np.asarray(quantiles, dtype=np.float64)
    exponnorm_values = exponnorm_cdf((q - loc) / scale, k)
    percentiles = []
    for epa, exponnorm_value in zip(quantiles, exponnorm_values.tolist()):
        i = total_N - bisect_left(sorted_epas, epa)
        percentile = exponnorm_value
        if i < cutoff_N:
            # scipy's `expon._cdf`: -expm1(-x).
            expon_value = float(-fm.expm1(np.asarray([-((epa - e_loc) / e_scale)]))[0])
            expon_value = 1 - cutoff_N / total_N * (1 - expon_value)
            # Linearly interpolate between the two distributions from 10% to 5%
            expon_frac = min(1, 2 * (cutoff_N - i) / cutoff_N)
            percentile = expon_frac * expon_value + (1 - expon_frac) * exponnorm_value
        percentiles.append(percentile)
    outs = distrib_ppf(np.asarray(percentiles, dtype=np.float64)).tolist()
    # Plain floats, so the file and the vectors carry exactly the doubles used here.
    return {
        "epa": [float(epa) for epa in quantiles],
        "norm": [float(NORM_MEAN + NORM_SD * out) for out in outs],
    }


def norm_epa_from_table(table: NormEpaTable, epa: float) -> float:
    """The normalised EPA at ``epa``: below the first point the first value, above the last
    the last, else the line between the two points around it. ``bisect_left`` leaves
    ``x0 < epa <= x1``, so equal points never divide by zero. The pages' copy
    (``normEpa``) performs the same operations in the same order."""
    quantiles, quantile_norm_epas = table["epa"], table["norm"]
    i = bisect_left(quantiles, epa)
    if i == 0:
        return quantile_norm_epas[0]
    if i == 101:
        return quantile_norm_epas[100]

    x0 = quantiles[i - 1]
    x1 = quantiles[i]
    y0 = quantile_norm_epas[i - 1]
    y1 = quantile_norm_epas[i]

    return y0 + (y1 - y0) * (epa - x0) / (x1 - x0)


def get_epa_to_norm_epa_func(year_epas: List[float]) -> Callable[[float], float]:
    table = norm_epa_table(year_epas)
    return lambda epa: norm_epa_from_table(table, epa)
