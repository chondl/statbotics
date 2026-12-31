from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from src.db.models import Event, Match, TeamEvent, TeamYear, Year
from src.models.epa import fixed_math
from src.models.epa.breakdown import (
    get_score_from_breakdown,
    post_process_attrib,
    post_process_breakdown,
)
from src.models.epa.constants import (
    ELIM_WEIGHT,
    MEAN_REVERSION,
    SANDBOX_SEED_COUNT,
)
from src.models.epa.init import earlier_team_years, get_init_epa
from src.models.epa.math import EPARating
from src.models.template import Model
from src.models.types import AlliancePred, Attribution, MatchPred
from src.tba.breakdown import all_keys
from src.types.enums import MatchWinner
from src.utils.utils import r


class SandboxRatings(Dict[int, EPARating]):
    """Event-scoped ratings that fork from the real ones on first touch."""

    def __init__(self, base: Dict[int, EPARating]):
        super().__init__()
        self._base = base

    def __missing__(self, team: int) -> EPARating:
        forked = EPARating(np.array(self._base[team].mean, copy=True))
        self[team] = forked
        return forked


class SandboxCounts(Dict[int, int]):
    """Event-scoped match counts, seeded at SANDBOX_SEED_COUNT."""

    def __init__(self, seed: int):
        super().__init__()
        self._seed = seed

    def __missing__(self, team: int) -> int:
        self[team] = self._seed
        return self._seed


class InitRating:
    """The rating of a team the season did not seed: one rating shared by every team
    that takes it, as ``defaultdict(lambda: init_rating)`` gave. A named class so the
    model's state pickles (a saved point, ``src/watcher/engine.py``)."""

    def __init__(self, rating: EPARating):
        self.rating = rating

    def __call__(self) -> EPARating:
        return self.rating


# The fields of a match and of a team event or team year that rating a season writes
# (``record_match``, ``Model.process_match``, ``post_record_team``, ``start_season``).
_TEAM_FIELDS_2016 = (
    "auto_epa",
    "teleop_epa",
    "endgame_epa",
    "rp_1_epa",
    "rp_2_epa",
    "rp_3_epa",
    "tiebreaker_epa",
) + tuple(f"comp_{i}_epa" for i in range(10))


class EPA(Model):
    k: float

    @staticmethod
    def written_fields(
        year_num: int,
    ) -> Tuple[Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]:
        """The fields rating a season of ``year_num`` writes: of a rated match, of a
        team event, of a team year. A saved point keeps these of the objects before
        it and nothing else (``src/watcher/engine.py``); kept beside the writers below
        so a new field written is a new field kept."""
        match = ["pre_epas", "epas", "epa_win_prob", "epa_winner"]
        match += ["epa_red_score_pred", "epa_blue_score_pred"]
        team = ["epa"]
        if year_num >= 2016:
            match += ["epa_red_rp_1_pred", "epa_blue_rp_1_pred"]
            match += ["epa_red_rp_2_pred", "epa_blue_rp_2_pred"]
            if year_num >= 2025:
                match += ["epa_red_rp_3_pred", "epa_blue_rp_3_pred"]
            team += list(_TEAM_FIELDS_2016)
        return tuple(match), tuple(team), ("epa_start", *team)

    def saved_state(self) -> Any:
        """The ratings, counts and sandboxes between two matches, in one object so a
        pickle keeps what they share (a sandbox forks from the real ratings; unseeded
        teams share one rating)."""
        if self._real_state is not None:
            raise RuntimeError("the model's state is saved between matches, never inside a sandbox")
        return (self.epas, self.counts, self._sandboxes)

    def resume_season(self, year: Year, state: Any) -> None:
        """Rate on from ``saved_state``'s object, as ``start_season`` and every match
        before it left the model."""
        super().resume_season(year, state)
        self.k = EPA.k_func(self.year_num)
        self.epas, self.counts, self._sandboxes = state
        self._real_state = None

    def __init__(self):
        super().__init__()
        self._sandboxes: Dict[str, Tuple[SandboxRatings, SandboxCounts]] = {}
        self._real_state: Optional[Tuple[Dict[int, EPARating], Dict[int, int]]] = None

    def enter_sandbox(self, event_key: str) -> None:
        sandbox = self._sandboxes.get(event_key)
        if sandbox is None:
            # Built while self.epas is still the real dict, so the fork base is
            # the team's true rating -- never another event's sandbox.
            sandbox = (SandboxRatings(self.epas), SandboxCounts(SANDBOX_SEED_COUNT))
            self._sandboxes[event_key] = sandbox
        self._real_state = (self.epas, self.counts)
        self.epas, self.counts = sandbox

    def exit_sandbox(self) -> None:
        if self._real_state is None:
            return
        self.epas, self.counts = self._real_state
        self._real_state = None

    @staticmethod
    def k_func(year: int) -> float:
        return -5 / 8 if year >= 2008 else -5 / 12

    @staticmethod
    def margin_func(year: int, x: int) -> float:
        if year in [2002, 2003]:
            return 1
        return 0

    @staticmethod
    def percent_func(year: int, x: int) -> float:
        prev = min(0.5, max(0.3, 0.5 - 0.2 / 6 * (x - 6)))
        if year <= 2015:
            return 1 / 2 * prev
        return 2 / 3 * prev

    def start_season(
        self,
        year: Year,
        all_team_years: Dict[int, Dict[int, TeamYear]],
        team_years: Dict[str, TeamYear],
    ) -> None:
        super().start_season(year, all_team_years, team_years)
        self.k = EPA.k_func(self.year_num)

        init_rating = get_init_epa(year, None, None, MEAN_REVERSION)
        self.epas: Dict[int, EPARating] = defaultdict(InitRating(init_rating))
        self.counts: Dict[int, int] = defaultdict(int)
        self._sandboxes = {}
        self._real_state = None

        for team_year in team_years.values():
            num = team_year.team

            past_team_year_1, past_team_year_2 = earlier_team_years(
                num, self.year_num, all_team_years
            )

            # did not compete in events before champs
            mean_reversion = MEAN_REVERSION
            if year.year == 2026 and team_year.district == "isr":
                mean_reversion = 0

            rating = get_init_epa(
                year, past_team_year_1, past_team_year_2, mean_reversion
            )

            self.epas[num] = rating
            team_year.epa_start = r(rating.mean[0], 2)
            # Records TeamYear EPA stats if no matches played yet
            self.post_record_team(num, None, team_year)

    def predict_match(
        self, match: Match, event: Event
    ) -> Tuple[float, AlliancePred, AlliancePred]:
        year, key, elim = self.year_num, match.key, match.elim
        # week = event.week
        # event_type = event.type

        rp_1s: List[float] = []
        rp_2s: List[float] = []
        rp_3s: List[float] = []

        breakdowns: List[Any] = []

        red_teams = match.get_red()[: self.num_teams]
        blue_teams = match.get_blue()[: self.num_teams]
        for teams, opp_teams in [(red_teams, blue_teams), (blue_teams, red_teams)]:
            pred_mean = np.array([self.epas[t].mean for t in teams]).sum(axis=0)  # type: ignore
            # pred_sd = np.array([np.sqrt(self.epas[t].var) for t in teams]).sum(axis=0)  # type: ignore
            opp_pred_mean = np.array([self.epas[t].mean for t in opp_teams]).sum(axis=0)  # type: ignore

            pred_mean = post_process_breakdown(year, key, pred_mean, opp_pred_mean)

            keys = all_keys[year]
            rp_1, rp_2, rp_3 = 0, 0, 0
            if year >= 2016:
                rp_1 = pred_mean[keys.index("rp_1")]
                rp_2 = pred_mean[keys.index("rp_2")]
                if year >= 2025:
                    rp_3 = pred_mean[keys.index("rp_3")]

            rp_1s.append(rp_1)
            rp_2s.append(rp_2)
            rp_3s.append(rp_3)

            breakdowns.append(pred_mean)

        red_score = get_score_from_breakdown(
            key, year, breakdowns[0], breakdowns[1], rp_1s[0], rp_2s[0], rp_3s[0], elim
        )

        blue_score = get_score_from_breakdown(
            key, year, breakdowns[1], breakdowns[0], rp_1s[1], rp_2s[1], rp_3s[1], elim
        )

        norm_diff = (red_score - blue_score) / self.year_obj.score_sd
        # 10 ** y the same on every machine (`fixed_math`; the platform's pow differs in the
        # last bit).
        win_prob = 1 / (1 + fixed_math.pow10(self.k * norm_diff))

        foul_rate = self.year_obj.get_foul_rate()
        red_score_with_fouls = red_score * (1 + foul_rate)
        blue_score_with_fouls = blue_score * (1 + foul_rate)
        red_pred = AlliancePred(
            red_score_with_fouls, breakdowns[0], rp_1s[0], rp_2s[0], rp_3s[0]
        )
        blue_pred = AlliancePred(
            blue_score_with_fouls, breakdowns[1], rp_1s[1], rp_2s[1], rp_3s[1]
        )

        return win_prob, red_pred, blue_pred

    def attribute_match(
        self,
        match: Match,
        red_pred: AlliancePred,
        blue_pred: AlliancePred,
    ) -> Dict[int, Attribution]:
        out: Dict[int, Attribution] = {}

        red_bd, blue_bd = match.get_breakdowns()
        red_teams = match.get_red()[: self.num_teams]
        blue_teams = match.get_blue()[: self.num_teams]
        for teams, bd, pred_bd, opp_bd, opp_pred_bd in [
            (red_teams, red_bd, red_pred.breakdown, blue_bd, blue_pred.breakdown),
            (blue_teams, blue_bd, blue_pred.breakdown, red_bd, red_pred.breakdown),
        ]:
            my_err = bd - pred_bd
            opp_err = opp_bd - opp_pred_bd
            for t in teams:
                margin = EPA.margin_func(self.year_num, self.counts[t])
                err = (my_err - margin * opp_err) / (1 + margin)
                attrib = post_process_attrib(
                    self.year_obj, self.epas[t].mean, err / self.num_teams, match.elim
                )
                out[t] = Attribution(attrib)

        return out

    def update_team(self, team: int, attrib: Attribution, match: Match) -> None:
        weight = ELIM_WEIGHT if match.elim else 1
        percent = EPA.percent_func(self.year_num, self.counts[team])
        self.epas[team].add_obs(attrib.epa, percent, weight)
        if not match.elim:
            self.counts[team] += 1

    def pre_record_team(self, team: int, te: TeamEvent, ty: TeamYear) -> Dict[str, Any]:
        rounded_mean: Any = np.round(self.epas[team].mean, 2)
        result: Dict[str, Any] = {"epa": float(rounded_mean[0])}

        if self.year_num >= 2016:
            result["auto_epa"] = float(rounded_mean[1])
            result["teleop_epa"] = float(rounded_mean[2])
            result["endgame_epa"] = float(rounded_mean[3])
            result["rp_1_epa"] = round(float(self.epas[team].mean[4]), 4)
            result["rp_2_epa"] = round(float(self.epas[team].mean[5]), 4)
            result["rp_3_epa"] = round(float(self.epas[team].mean[6]), 4)
            result["tiebreaker_epa"] = float(rounded_mean[7])
            for i in range(0, 10):
                result[f"comp_{i}_epa"] = float(rounded_mean[i + 8])

        return result

    def post_record_team(
        self,
        team: int,
        te: Optional[TeamEvent],
        ty: Optional[TeamYear],
    ) -> Dict[str, Any]:
        rounded_mean: Any = np.round(self.epas[team].mean, 2)
        result: Dict[str, Any] = {"epa": float(rounded_mean[0])}

        if te is not None:
            te.epa = float(rounded_mean[0])

            if self.year_num >= 2016:
                te.auto_epa = float(rounded_mean[1])
                te.teleop_epa = float(rounded_mean[2])
                te.endgame_epa = float(rounded_mean[3])
                te.rp_1_epa = round(float(self.epas[team].mean[4]), 4)
                te.rp_2_epa = round(float(self.epas[team].mean[5]), 4)
                te.rp_3_epa = round(float(self.epas[team].mean[6]), 4)
                te.tiebreaker_epa = float(rounded_mean[7])
                for i in range(0, 10):
                    setattr(te, f"comp_{i}_epa", float(rounded_mean[i + 8]))

        if ty is not None:
            ty.epa = float(rounded_mean[0])

            if self.year_num >= 2016:
                ty.auto_epa = float(rounded_mean[1])
                ty.teleop_epa = float(rounded_mean[2])
                ty.endgame_epa = float(rounded_mean[3])
                ty.rp_1_epa = round(float(self.epas[team].mean[4]), 4)
                ty.rp_2_epa = round(float(self.epas[team].mean[5]), 4)
                ty.rp_3_epa = round(float(self.epas[team].mean[6]), 5)
                ty.tiebreaker_epa = float(rounded_mean[7])
                for i in range(0, 10):
                    setattr(ty, f"comp_{i}_epa", float(rounded_mean[i + 8]))

        if self.year_num >= 2016:
            result["auto_epa"] = float(rounded_mean[1])
            result["teleop_epa"] = float(rounded_mean[2])
            result["endgame_epa"] = float(rounded_mean[3])
            result["rp_1_epa"] = round(float(self.epas[team].mean[4]), 4)
            result["rp_2_epa"] = round(float(self.epas[team].mean[5]), 4)
            result["rp_3_epa"] = round(float(self.epas[team].mean[6]), 4)
            result["tiebreaker_epa"] = float(rounded_mean[7])
            for i in range(0, 10):
                result[f"comp_{i}_epa"] = float(rounded_mean[i + 8])

        return result

    def record_match(self, match: Match, match_pred: MatchPred) -> None:
        match.epa_win_prob = r(match_pred.win_prob, 4)
        match.epa_winner = (
            MatchWinner.RED if match_pred.win_prob >= 0.5 else MatchWinner.BLUE
        )

        match.epa_red_score_pred = r(match_pred.red_score, 2)
        match.epa_blue_score_pred = r(match_pred.blue_score, 2)

        if self.year_num >= 2016:
            match.epa_red_rp_1_pred = r(match_pred.red_rp_1 or 0, 4)
            match.epa_blue_rp_1_pred = r(match_pred.blue_rp_1 or 0, 4)
            match.epa_red_rp_2_pred = r(match_pred.red_rp_2 or 0, 4)
            match.epa_blue_rp_2_pred = r(match_pred.blue_rp_2 or 0, 4)
            if self.year_num >= 2025:
                match.epa_red_rp_3_pred = r(match_pred.red_rp_3 or 0, 4)
                match.epa_blue_rp_3_pred = r(match_pred.blue_rp_3 or 0, 4)
