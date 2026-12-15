"""The Most improved teams rule (details, section 4) on made-up team years."""

from statistics import NormalDist

from records_data import team_year
from src.site import records_teams
from src.site.records_teams import IMPROVED_CLIP, IMPROVED_UPPER_WEIGHT, most_improved, standing

Y = 2019


def DEFAULT() -> float:
    return 23.74


def ty(team, start, now, count=12):
    return team_year(team, Y, epa=now, epa_start=start, count=count)


def test_the_weight_above_the_middle_is_one_named_constant():
    assert IMPROVED_UPPER_WEIGHT == 1.5
    q = NormalDist().inv_cdf(0.84)
    assert standing(0.84) == q * IMPROVED_UPPER_WEIGHT
    assert standing(0.16) == NormalDist().inv_cdf(0.16)
    assert standing(0.5) == 0


def test_percentiles_are_held_inside_the_clip_before_the_quantile():
    assert IMPROVED_CLIP == (0.0005, 0.9995)
    assert standing(0.0) == standing(0.0005) == NormalDist().inv_cdf(0.0005)
    assert standing(1.0) == standing(0.9995)


def test_the_field_leaves_out_default_starts_placeholders_and_short_seasons():
    tys = [
        ty(1, 10.0, 20.0),
        ty(2, 20.0, 10.0),
        ty(3, DEFAULT(), 99.0),  # no earlier season
        ty(9990, 5.0, 99.0),  # placeholder
        ty(4, 1.0, 99.0, count=11),  # 11 matches
    ]
    order, improved = most_improved(tys, DEFAULT)
    assert order == [1, 2]
    assert set(improved) == {1, 2}


def test_mid_rank_percentiles_and_the_score():
    # Four teams; the start order is reversed by now.
    tys = [ty(1, 10.0, 40.0), ty(2, 20.0, 30.0), ty(3, 30.0, 20.0), ty(4, 40.0, 10.0)]
    order, improved = most_improved(tys, DEFAULT)
    assert order == [1, 2, 3, 4]
    one = improved[1]
    # Team 1: lowest start (0 below, itself level: 0.5 of 4 = 12.5%), highest now (87.5%).
    assert (one["pct_start"], one["pct_now"]) == (12.5, 87.5)
    assert one["score"] == round(standing(0.875) - standing(0.125), 2)
    assert (one["epa_start"], one["epa_now"]) == (10.0, 40.0)
    assert improved[4]["score"] == -one["score"]


def test_level_starting_epas_share_their_mid_rank():
    tys = [ty(1, 10.0, 10.0), ty(2, 10.0, 20.0), ty(3, 30.0, 30.0)]
    _, improved = most_improved(tys, DEFAULT)
    assert improved[1]["pct_start"] == improved[2]["pct_start"] == round(100 / 3, 1)


def test_the_default_start_is_the_one_the_epa_model_gives_a_team_with_no_earlier_season():
    from src.db.models import Year
    from src.models.epa.main import EPA
    from src.site.records_files import default_start

    year = Year(year=2015, score_mean=60.0, score_sd=20.0)
    new, back = team_year(1, 2015), team_year(2, 2015)
    earlier = {2014: {2: team_year(2, 2014, norm_epa=1800.0)}}
    EPA().start_season(year, earlier, {"1": new, "2": back})
    objs = (year, {}, {}, {}, {}, {})
    assert new.epa_start == default_start(objs)
    assert back.epa_start != default_start(objs)


def test_equal_scores_go_to_the_higher_epa_now(monkeypatch):
    monkeypatch.setattr(records_teams, "standing", lambda p: 0.0)
    tys = [ty(1, 10.0, 10.0), ty(2, 20.0, 30.0), ty(3, 30.0, 20.0)]
    order, _ = most_improved(tys, DEFAULT)
    assert order == [2, 3, 1]
