"""Elementary functions whose results are the same on every machine.

Why: the pipeline publishes values computed from exponentials, logarithms and the normal
distribution's functions (the season figures file's normalised-EPA table carries full doubles),
and the tick, the watcher and the nightly pass must publish the same bytes wherever they run.
The host's maths library and numpy's processor-dependent loops do not agree in the last bit
(numpy evaluates ``exp`` and ``log`` with its own vector code on processors that have it, and
each platform's compiled scipy and libm round differently): seen Sat 2026-12-26, an x86
container's table and an aarch64 machine's differed in 11 of 101 values.

How: every function here uses only IEEE-754 basic operations (``+ - * /``, comparisons) and
exact ones (``frexp``, ``ldexp``, ``rint``, ``abs``, selection), each a separate operation, so
each result is the same bit pattern on every machine that rounds by IEEE-754, whatever its
processor features, maths library or thread count. Sums of many terms are ``math.fsum``
(correctly rounded). Python never fuses a multiply and an add; numpy's element-wise ufuncs are
one operation each. ``tests/test_fixed_math.py`` holds each function to the platform's within a
unit or two in the last place and holds this module to calling no library function.

Each function has a vector form (numpy arrays of float64, for the fit) and a scalar form (plain
floats, for the rating code's sigmoids). The algorithms are fdlibm's ``exp`` and ``log``, a
Taylor ``expm1`` near zero, and for the normal distribution the series
``erf(t) = 2/sqrt(pi) exp(-t^2) sum 2^n t^(2n+1) / (1*3*...*(2n+1))`` (all terms positive) below
``T_SPLIT`` and the continued fraction for ``erfc`` above it.
"""

import math
from typing import Any, List

import numpy as np

# --- exp and log (fdlibm) ------------------------------------------------------------------

LN2_HI = 6.93147180369123816490e-01  # ln 2's high part: n * LN2_HI is exact for |n| < 2**11
LN2_LO = 1.90821492927058770002e-10
INV_LN2 = 1.44269504088896338700e00
P1 = 1.66666666666666019037e-01
P2 = -2.77777777770155933842e-03
P3 = 6.61375632143793436117e-05
P4 = -1.65339022054652515390e-06
P5 = 4.13813679705723846039e-08
EXP_OVER = 7.09782712893383973096e02  # above: inf
EXP_UNDER = -7.45133219101941108420e02  # below: 0

LG1 = 6.666666666666735130e-01
LG2 = 3.999999999940941908e-01
LG3 = 2.857142874366239149e-01
LG4 = 2.222219843214978396e-01
LG5 = 1.818357216161805012e-01
LG6 = 1.531383769920937332e-01
LG7 = 1.479819860511658591e-01
SQRT_HALF = 7.07106781186547524401e-01


# --- the normal distribution -----------------------------------------------------------------

SQRT1_2 = 7.07106781186547524401e-01  # 1/sqrt(2), as scipy's ndtr uses it
TWO_OVER_SQRT_PI = 1.12837916709551257390e00
INV_SQRT_PI = 5.64189583547756286948e-01
LOG_HALF_INV_SQRT_PI = -1.2655121234846453965e00  # log(1 / (2 sqrt(pi)))
T_SPLIT = 1.0
SERIES_TERMS = 32  # the last term below 1e-19 of the sum for |t| < 1
CF_DEPTH = 200


def _series_coefficients(n: int) -> List[float]:
    # 2^k / (1*3*...*(2k+1)), each the correctly rounded double of the exact rational.
    out, num, den = [], 1, 1
    for k in range(n):
        den *= 2 * k + 1
        out.append(num / den)  # int / int is correctly rounded
        num *= 2
    return out


SERIES = _series_coefficients(SERIES_TERMS)


# --- vector forms --------------------------------------------------------------------------


def exp(x: Any) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        k = np.rint(x * INV_LN2)
        hi = x - k * LN2_HI
        lo = k * LN2_LO
        r = hi - lo
        t = r * r
        c = r - t * (P1 + t * (P2 + t * (P3 + t * (P4 + t * P5))))
        y = 1.0 - ((lo - (r * c) / (2.0 - c)) - hi)
        out = np.ldexp(y, np.clip(k, -2000, 2000).astype(np.int64))
        out = np.where(x > EXP_OVER, np.inf, out)
        out = np.where(x < EXP_UNDER, 0.0, out)
        return np.where(np.isnan(x), np.nan, out)


def log(x: Any) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        m, e = np.frexp(x)
        low = m < SQRT_HALF
        m = np.where(low, m * 2.0, m)
        k = (e - np.where(low, 1, 0)).astype(np.float64)
        f = m - 1.0
        s = f / (2.0 + f)
        z = s * s
        w = z * z
        t1 = w * (LG2 + w * (LG4 + w * LG6))
        t2 = z * (LG1 + w * (LG3 + w * (LG5 + w * LG7)))
        r = t2 + t1
        hfsq = 0.5 * f * f
        out = k * LN2_HI - ((hfsq - (s * (hfsq + r) + k * LN2_LO)) - f)
        out = np.where(x == 0.0, -np.inf, out)
        out = np.where(x < 0.0, np.nan, out)
        out = np.where(np.isinf(x) & (x > 0), np.inf, out)
        return np.where(np.isnan(x), np.nan, out)


def expm1(x: Any) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64)
    small = np.abs(x) < 0.34657359027997264  # ln 2 / 2
    # Taylor to x**18 / 18!: below 1e-24 relative at the edge.
    with np.errstate(over="ignore", invalid="ignore"):  # the branch not taken may overflow
        acc = np.ones_like(x)
        for n in range(18, 1, -1):
            acc = 1.0 + acc * x / float(n)
        series = x * acc
        return np.where(small, series, exp(x) - 1.0)


def _square(a: np.ndarray) -> "tuple[np.ndarray, np.ndarray]":
    """a*a as hi + lo exactly (Dekker's product, basic operations only)."""
    p = a * a
    t = _SPLITTER * a
    hi = t - (t - a)
    lo = a - hi
    return p, ((hi * hi - p) + 2.0 * (hi * lo)) + lo * lo


def _half_square(x: np.ndarray) -> "tuple[np.ndarray, np.ndarray]":
    """x*x/2 as hi + lo exactly: t^2 for t = x/sqrt(2) without t's rounding, which costs t^2
    ulps of relative error in exp(-t^2)."""
    hi, lo = _square(x)
    return 0.5 * hi, 0.5 * lo


def _exp_neg_half_square(x: np.ndarray) -> np.ndarray:
    hi, lo = _half_square(x)
    return exp(-hi) * (1.0 - lo)


def _erf_series(x: np.ndarray, a: np.ndarray) -> np.ndarray:
    """erf(a), a = |x|/sqrt(2) < T_SPLIT: 2/sqrt(pi) a exp(-a^2) sum 2^n a^(2n)/(1*3*...*(2n+1))."""
    z = a * a
    acc = np.zeros_like(a)
    for c in reversed(SERIES):
        acc = c + z * acc
    return TWO_OVER_SQRT_PI * a * _exp_neg_half_square(x) * acc


def _erfc_k(a: np.ndarray) -> np.ndarray:
    """K(a) with erfc(a) = exp(-a^2) K(a) / sqrt(pi), a >= T_SPLIT: the continued fraction
    1/(a + (1/2)/(a + 1/(a + (3/2)/(a + ...)))), evaluated from depth CF_DEPTH (within an ulp
    at a = 1)."""
    acc = np.zeros_like(a)
    for n in range(CF_DEPTH, 0, -1):
        acc = (n * 0.5) / (a + acc)
    return 1.0 / (a + acc)


def _parts(x: np.ndarray) -> "tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]":
    """(series mask, erf(|t|) on it, fraction mask, K(|t|) on it), t = x/sqrt(2); each computed
    on its own elements only."""
    a = np.abs(x * SQRT1_2)
    finite = np.isfinite(x)
    series = finite & (a < T_SPLIT)
    frac = finite & ~series
    erf_s = np.zeros_like(x)
    k = np.zeros_like(x)
    if series.any():
        erf_s[series] = _erf_series(x[series], a[series])
    if frac.any():
        k[frac] = _erfc_k(a[frac])
    return series, erf_s, frac, k


def ndtr(x: Any) -> np.ndarray:
    """The standard normal distribution function."""
    x = np.atleast_1d(np.asarray(x, dtype=np.float64))
    with np.errstate(over="ignore", under="ignore", invalid="ignore", divide="ignore"):
        series, erf_s, frac, k = _parts(x)
        half_erfc = 0.5 * (_exp_neg_half_square(x) * k * INV_SQRT_PI)
        pos = x >= 0
        out = np.where(series, np.where(pos, 0.5 + 0.5 * erf_s, 0.5 - 0.5 * erf_s),
                       np.where(pos, 1.0 - half_erfc, half_erfc))
        out = np.where(np.isposinf(x), 1.0, np.where(np.isneginf(x), 0.0, out))
        return np.where(np.isnan(x), np.nan, out)


def log1p(y: Any) -> np.ndarray:
    """log(1 + y) for y > -1, with y's own precision kept near 0 (Goldberg's correction)."""
    y = np.asarray(y, dtype=np.float64)
    w = 1.0 + y
    with np.errstate(divide="ignore", invalid="ignore"):
        corrected = log(w) * (y / (w - 1.0))
    return np.where(w == 1.0, y, corrected)


def log_ndtr(x: Any) -> np.ndarray:
    """log of the standard normal distribution function, without underflow far below 0."""
    x = np.atleast_1d(np.asarray(x, dtype=np.float64))
    with np.errstate(over="ignore", under="ignore", invalid="ignore", divide="ignore"):
        series, erf_s, frac, k = _parts(x)
        pos = x >= 0
        # Above 0: log(1 - q), q = erfc(t)/2 from whichever part holds it.
        q = np.where(series, 0.5 - 0.5 * erf_s, 0.5 * (_exp_neg_half_square(x) * k * INV_SQRT_PI))
        upper = log1p(-q)
        # Below 0: log(erfc(|t|)/2); far below, -t^2 + log(K) + log(1/(2 sqrt(pi))).
        hi, lo = _half_square(x)
        lower_frac = ((LOG_HALF_INV_SQRT_PI + log(np.where(frac, k, 1.0))) - hi) - lo
        lower_series = log(0.5 - 0.5 * erf_s)
        out = np.where(pos, upper, np.where(series, lower_series, lower_frac))
        out = np.where(np.isposinf(x), 0.0, np.where(np.isneginf(x), -np.inf, out))
        return np.where(np.isnan(x), np.nan, out)


def fsum(x: Any) -> float:
    return math.fsum(np.asarray(x, dtype=np.float64).tolist())


# --- scalar forms ----------------------------------------------------------------------------


def exp_scalar(x: float) -> float:
    x = float(x)
    if x != x:
        return x
    if x > EXP_OVER:
        return math.inf
    if x < EXP_UNDER:
        return 0.0
    k = round(x * INV_LN2)  # round half to even, as numpy's rint
    hi = x - k * LN2_HI
    lo = k * LN2_LO
    r = hi - lo
    t = r * r
    c = r - t * (P1 + t * (P2 + t * (P3 + t * (P4 + t * P5))))
    y = 1.0 - ((lo - (r * c) / (2.0 - c)) - hi)
    return math.ldexp(y, k)


def log_scalar(x: float) -> float:
    x = float(x)
    if x != x or x < 0.0:
        return math.nan
    if x == 0.0:
        return -math.inf
    if x == math.inf:
        return math.inf
    m, e = math.frexp(x)
    if m < SQRT_HALF:
        m *= 2.0
        e -= 1
    k = float(e)
    f = m - 1.0
    s = f / (2.0 + f)
    z = s * s
    w = z * z
    t1 = w * (LG2 + w * (LG4 + w * LG6))
    t2 = z * (LG1 + w * (LG3 + w * (LG5 + w * LG7)))
    r = t2 + t1
    hfsq = 0.5 * f * f
    return k * LN2_HI - ((hfsq - (s * (hfsq + r) + k * LN2_LO)) - f)


_SPLITTER = 134217729.0  # 2 to the 27th plus 1, Dekker's split


def normal_inv_cdf(p: float) -> float:
    """The standard normal distribution's inverse: Wichura's AS241 (PPND16), the algorithm and
    coefficients of CPython's `statistics.NormalDist.inv_cdf` (whose C copy is compiled per
    platform and calls the platform's log), with `log_scalar`."""
    q = p - 0.5
    if abs(q) <= 0.425:
        r = 0.180625 - q * q
        num = (((((((2.5090809287301226727e+3 * r + 3.3430575583588128105e+4) * r
                    + 6.7265770927008700853e+4) * r + 4.5921953931549871457e+4) * r
                  + 1.3731693765509461125e+4) * r + 1.9715909503065514427e+3) * r
                + 1.3314166789178437745e+2) * r + 3.3871328727963666080e+0) * q
        den = (((((((5.2264952788528545610e+3 * r + 2.8729085735721942674e+4) * r
                    + 3.9307895800092710610e+4) * r + 2.1213794301586595867e+4) * r
                  + 5.3941960214247511077e+3) * r + 6.8718700749205790830e+2) * r
                + 4.2313330701600911252e+1) * r + 1.0)
        return num / den
    r = p if q <= 0.0 else 1.0 - p
    r = math.sqrt(-log_scalar(r))
    if r <= 5.0:
        r = r - 1.6
        num = (((((((7.74545014278341407640e-4 * r + 2.27238449892691845833e-2) * r
                    + 2.41780725177450611770e-1) * r + 1.27045825245236838258e+0) * r
                  + 3.64784832476320460504e+0) * r + 5.76949722146069140550e+0) * r
                + 4.63033784615654529590e+0) * r + 1.42343711074968357734e+0)
        den = (((((((1.05075007164441684324e-9 * r + 5.47593808499534494600e-4) * r
                    + 1.51986665636164571966e-2) * r + 1.48103976427480074590e-1) * r
                  + 6.89767334985100004550e-1) * r + 1.67638483018380384940e+0) * r
                + 2.05319162663775882187e+0) * r + 1.0)
    else:
        r = r - 5.0
        num = (((((((2.01033439929228813265e-7 * r + 2.71155556874348757815e-5) * r
                    + 1.24266094738807843860e-3) * r + 2.65321895265761230930e-2) * r
                  + 2.96560571828504891230e-1) * r + 1.78482653991729133580e+0) * r
                + 5.46378491116411436990e+0) * r + 6.65790464350110377720e+0)
        den = (((((((2.04426310338993978564e-15 * r + 1.42151175831644588870e-7) * r
                    + 1.84631831751005468180e-5) * r + 7.86869131145613259100e-4) * r
                  + 1.48753612908506148525e-2) * r + 1.36929880922735805310e-1) * r
                + 5.99832206555887937690e-1) * r + 1.0)
    x = num / den
    return -x if q < 0.0 else x


def pow10(y: float) -> float:
    """10 ** y correctly rounded: a whole y up to 22 exactly (10 ** 22 is the largest power of
    ten a double holds exactly), any other in decimal arithmetic at 40 significant digits
    (`decimal`, whose power is computed from its correctly rounded exp and ln, by the same
    integer arithmetic on every machine), then rounded once to a double. inf gives inf, -inf
    0.0; not a number stays not a number, as `10 ** y` gave."""
    from decimal import Decimal, localcontext

    y = float(y)
    if y != y:
        return y
    if y == math.inf:
        return math.inf
    if y == -math.inf:
        return 0.0
    if y == int(y) and abs(y) <= 22:
        whole = int(y)
        return float(POWERS_OF_TEN_EXACT[whole]) if whole >= 0 else 1.0 / POWERS_OF_TEN_EXACT[-whole]
    with localcontext() as ctx:
        ctx.prec = 40
        ctx.Emax = 999999
        ctx.Emin = -999999
        return float(ctx.power(Decimal(10), Decimal(y)))


# 10 ** k for k = 0 .. 22, whole numbers (each exact as a double).
POWERS_OF_TEN_EXACT = tuple(int("1" + "0" * k) for k in range(23))
