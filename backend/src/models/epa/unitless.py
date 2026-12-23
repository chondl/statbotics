# type: ignore

from bisect import bisect_left
from typing import Callable, Dict, List

from scipy.stats import expon, exponnorm

from src.models.epa.constants import NORM_MEAN, NORM_SD

# The normalised-EPA table of a season: the 101 quantiles of its season teams' EPAs
# ("epa", ascending; equal points are possible) and the normalised EPA at each ("norm").
# The season figures file carries it (src/site/season_figures.py) and pages compute every
# team event's normalised EPA from it as norm_epa_from_table does, then round as r() does;
# the shared vectors tests/data/norm_epa_vectors.json hold both copies to each other.
NormEpaTable = Dict[str, List[float]]


def epa_to_unitless_epa(epa: float, mean: float, sd: float) -> float:
    return NORM_MEAN + NORM_SD * (epa - mean / 3) / sd


# For converting EPA to Norm EPA
distrib = exponnorm(1.6, -0.3, 0.2)


def norm_epa_table(year_epas: List[float]) -> NormEpaTable:
    desc_sorted_epas = sorted(year_epas, reverse=True)
    total_N, cutoff_N = len(desc_sorted_epas), int(len(desc_sorted_epas) / 10)
    exponnorm_disrib = expon_distrib = None
    if total_N > 0:
        exponnorm_disrib = exponnorm(*exponnorm.fit(desc_sorted_epas))
    if cutoff_N > 0:
        expon_distrib = expon(*expon.fit(desc_sorted_epas[:cutoff_N]))

    sorted_epas = desc_sorted_epas[::-1]

    def _get_norm_epa(epa: float) -> float:
        i = total_N - bisect_left(sorted_epas, epa)
        exponnorm_value: float = exponnorm_disrib.cdf(epa)
        percentile = exponnorm_value
        if i < cutoff_N:
            expon_value: float = expon_distrib.cdf(epa)
            expon_value = 1 - cutoff_N / total_N * (1 - expon_value)
            # Linearly interpolate between the two distributions from 10% to 5%
            expon_frac = min(1, 2 * (cutoff_N - i) / cutoff_N)
            percentile = expon_frac * expon_value + (1 - expon_frac) * exponnorm_value
        out: float = distrib.ppf(percentile)
        return NORM_MEAN + NORM_SD * out

    # get quantiles of year_epas, and linearly interpolate between norm_epas
    quantiles = [sorted_epas[((total_N - 1) * i) // 100] for i in range(101)]
    # Plain floats, so the file and the vectors carry exactly the doubles used here.
    return {
        "epa": [float(epa) for epa in quantiles],
        "norm": [float(_get_norm_epa(epa)) for epa in quantiles],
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
