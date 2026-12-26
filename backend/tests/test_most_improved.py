"""The Most improved teams rule (details, section 4) on made-up team years."""

from statistics import NormalDist

from records_data import team_year
from src.models.epa.fixed_math import normal_inv_cdf
from src.site import records_teams
from src.site.records_teams import (
    IMPROVED_CLIP,
    IMPROVED_UPPER_WEIGHT,
    from_earlier_season,
    most_improved,
    standing,
)

Y = 2019


def ALL(team: int) -> bool:
    return True


def ty(team, start, now, count=12):
    return team_year(team, Y, epa=now, epa_start=start, count=count)


def test_the_weight_above_the_middle_is_one_named_constant():
    assert IMPROVED_UPPER_WEIGHT == 1.5
    q = normal_inv_cdf(0.84)
    assert standing(0.84) == q * IMPROVED_UPPER_WEIGHT
    assert standing(0.16) == normal_inv_cdf(0.16)
    assert standing(0.5) == 0


def test_the_quantile_is_the_normal_inverse_the_same_on_every_machine():
    """CPython's ``NormalDist.inv_cdf`` is its C copy, compiled per platform (on this aarch64
    machine it differs from the same algorithm in plain Python in the last bit at 0.84, where no
    logarithm is taken: the compiler fuses its multiply-adds); the quantile is `fixed_math`'s,
    within a bound that leaves room for any host's own rounding."""
    for p in (0.0005, 0.01, 0.16, 0.5, 0.84, 0.99, 0.9995):
        assert abs(normal_inv_cdf(p) - NormalDist().inv_cdf(p)) <= 1e-14 * max(1.0, abs(NormalDist().inv_cdf(p)))


def test_percentiles_are_held_inside_the_clip_before_the_quantile():
    assert IMPROVED_CLIP == (0.0005, 0.9995)
    assert standing(0.0) == standing(0.0005) == normal_inv_cdf(0.0005)
    assert standing(1.0) == standing(0.9995)


def test_the_field_leaves_out_teams_with_no_earlier_season_placeholders_and_short_seasons():
    tys = [
        ty(1, 10.0, 20.0),
        ty(2, 20.0, 10.0),
        ty(3, 23.74, 99.0),  # no earlier season
        ty(9990, 5.0, 99.0),  # placeholder
        ty(4, 1.0, 99.0, count=11),  # 11 matches
    ]
    order, improved = most_improved(tys, lambda team: team != 3)
    assert order == [1, 2]
    assert set(improved) == {1, 2}


def test_mid_rank_percentiles_and_the_score():
    # Four teams; the start order is reversed by now.
    tys = [ty(1, 10.0, 40.0), ty(2, 20.0, 30.0), ty(3, 30.0, 20.0), ty(4, 40.0, 10.0)]
    order, improved = most_improved(tys, ALL)
    assert order == [1, 2, 3, 4]
    one = improved[1]
    # Team 1: lowest start (0 below, itself level: 0.5 of 4 = 12.5%), highest now (87.5%).
    assert (one["pct_start"], one["pct_now"]) == (12.5, 87.5)
    assert one["score"] == round(standing(0.875) - standing(0.125), 2)
    assert (one["epa_start"], one["epa_now"]) == (10.0, 40.0)
    assert improved[4]["score"] == -one["score"]


def test_level_starting_epas_share_their_mid_rank():
    tys = [ty(1, 10.0, 10.0), ty(2, 10.0, 20.0), ty(3, 30.0, 30.0)]
    _, improved = most_improved(tys, ALL)
    assert improved[1]["pct_start"] == improved[2]["pct_start"] == round(100 / 3, 1)


def test_a_start_is_from_an_earlier_season_exactly_when_the_epa_model_made_it_from_one():
    """Membership follows the model's own inputs, not the start's value:
    - 1 has no team year in the four seasons before: the default, out;
    - 2 has one with a norm_epa: in;
    - 3 has one with no norm_epa: the default, out;
    - 4 appeared only offseason the season before (no season match), with
      a norm_epa: the model starts it from that season, in;
    - 5's earlier seasons average exactly to the default's norm_epa, so its
      start equals the default by value; it was made from them: in;
    - 6's only team year is five seasons back, past what the model reads: out."""
    from src.db.models import Year
    from src.models.epa.constants import INIT_PENALTY, NORM_MEAN, NORM_SD, YEAR_ONE_WEIGHT
    from src.models.epa.main import EPA

    year = 2015
    init = NORM_MEAN - INIT_PENALTY * NORM_SD
    lo, hi = init - 30.0, init + 30.0 * YEAR_ONE_WEIGHT / (1 - YEAR_ONE_WEIGHT)
    earlier = {
        2014: {
            2: team_year(2, 2014, norm_epa=1800.0, count=20),
            3: team_year(3, 2014, norm_epa=None, count=0),
            4: team_year(4, 2014, norm_epa=1700.0, count=0),
            5: team_year(5, 2014, norm_epa=lo, count=20),
        },
        2013: {5: team_year(5, 2013, norm_epa=hi, count=20)},
        2010: {6: team_year(6, 2010, norm_epa=1900.0, count=20)},
    }
    season = {str(t): team_year(t, year) for t in range(1, 7)}
    EPA().start_season(Year(year=year, score_mean=60.0, score_sd=20.0), earlier, season)
    started = from_earlier_season(year, earlier)
    assert [t for t in range(1, 7) if started(t)] == [2, 4, 5]
    default = season["1"].epa_start
    assert season["3"].epa_start == season["6"].epa_start == default
    assert season["5"].epa_start == default  # the same value, a start from earlier seasons
    assert season["2"].epa_start != default and season["4"].epa_start != default


def test_equal_scores_go_to_the_higher_epa_now(monkeypatch):
    monkeypatch.setattr(records_teams, "standing", lambda p: 0.0)
    tys = [ty(1, 10.0, 10.0), ty(2, 20.0, 30.0), ty(3, 30.0, 20.0)]
    order, _ = most_improved(tys, ALL)
    assert order == [2, 3, 1]
