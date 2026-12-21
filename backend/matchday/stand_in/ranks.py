"""Rankings rebuilt from the qualification matches that have appeared (the match-day
rehearsal's design, "What it serves at a moment"), in the shape of TBA's 2026 rankings.

The 2026 sort orders, in TBA's order, each over the team's counted matches: ranking score
(ranking points per match), average match points (the alliance's `totalPoints` less its
`foulPoints`), average auto fuel points (`hubScore.autoPoints`), average tower points
(`totalTowerPoints`); then TBA's two unused orders, 0. `extra_stats` is the total ranking
points. A match counts for a team on its alliance unless the team is a surrogate there; a
match the team was disqualified in counts as played and adds 0 to every sort order and
nothing to its record (read from TBA's rows: 2026alhu's frc9401, qm69). Teams equal on all
four orders are ordered by team number (TBA does not publish FIRST's tie-break; with these
rules no final ranking of the 208 season events of the recording of Mon 2026-12-21 differs
from TBA's).
"""
from collections import defaultdict
from typing import Any, Dict, List

PRECISION = 2


def _row(team: str, s: Dict[str, float]) -> Dict[str, Any]:
    n = s["n"]
    orders = [s["rp"] / n, s["match"] / n, s["auto_fuel"] / n, s["tower"] / n]
    return {
        "rank": 0,
        "team_key": team,
        "record": {"wins": int(s["wins"]), "losses": int(s["losses"]), "ties": int(s["ties"])},
        "qual_average": None,
        "matches_played": int(n),
        "dq": int(s["dq"]),
        "sort_orders": [round(v, PRECISION) for v in orders] + [0.0, 0.0],
        "extra_stats": [int(s["rp"])],
        "_key": orders,
    }


def rebuild(matches: List[Dict[str, Any]], final: Dict[str, Any]) -> Dict[str, Any]:
    """TBA's rankings answer as it stands after `matches` (qualification matches, scored):
    the rows, and the recorded `final` answer's `sort_order_info` and `extra_stats_info`."""
    stats: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for m in matches:
        for side in ("red", "blue"):
            a, b = m["alliances"][side], m["score_breakdown"][side]
            for team in a["team_keys"]:
                if team in a.get("surrogate_team_keys", []):
                    continue
                s = stats[team]
                s["n"] += 1
                if team in a.get("dq_team_keys", []):
                    s["dq"] += 1
                    continue
                s["rp"] += b["rp"]
                s["match"] += b["totalPoints"] - b["foulPoints"]
                s["auto_fuel"] += b["hubScore"]["autoPoints"]
                s["tower"] += b["totalTowerPoints"]
                won = m["winning_alliance"]
                s["wins" if won == side else "ties" if won == "" else "losses"] += 1
    rows = [_row(team, s) for team, s in stats.items()]
    rows.sort(key=lambda r: [-v for v in r["_key"]] + [int(r["team_key"][3:])])
    for i, r in enumerate(rows):
        r["rank"] = i + 1
        del r["_key"]
    return {"rankings": rows, "extra_stats_info": final.get("extra_stats_info"),
            "sort_order_info": final.get("sort_order_info")}
