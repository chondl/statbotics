"""How many week-1 rows hold only a team's starting rating (the team has played no match of
the season), so are a function of last seasons' normalised EPA and the season's averages?
And how many rows of each kind change at each week-1 score."""
import json
import os
import pickle
import sys
from collections import Counter

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())


def main():
    state = pickle.load(open(f"{OUT}/data/state.pkl", "rb"))
    _, objs = state["b"]
    ref_b = pickle.load(open(f"{OUT}/data/rows.pkl", "rb"))["b"]
    year, tys, events, tes, matches = objs[:5]
    played_team = {ty.team for ty in tys.values() if ty.count > 0}
    out = {}
    ty_changed = set(ref_b["team_years"])
    te_changed = set(ref_b["team_events"])
    out["team_years"] = Counter(
        "start_only" if tys[k].team not in played_team else "played" for k in ty_changed)
    out["team_events"] = Counter(
        ("start_only" if tes[k].team not in played_team else ("played_here" if tes[k].count > 0 else "team_played_elsewhere"))
        for k in te_changed)
    # check: for a start-only team event, every epa figure equals the start
    bad = 0
    for k in te_changed:
        te = tes[k]
        if te.team in played_team:
            continue
        if not (te.epa == te.epa_start and (te.epa_mean in (None, te.epa_start)) and (te.epa_max in (None, te.epa_start))):
            bad += 1
    out["start_only_team_events_whose_epa_is_not_start"] = bad
    bad = 0
    for k in ty_changed:
        ty = tys[k]
        if ty.team in played_team:
            continue
        if not (ty.epa == ty.epa_start):
            bad += 1
    out["start_only_team_years_whose_epa_is_not_start"] = bad
    m_status = Counter(str(getattr(m.status, "value", m.status)) for k, m in matches.items() if k in ref_b["matches"])
    out["matches"] = m_status
    out["events"] = len(ref_b["events"])
    n_start = out["team_years"]["start_only"] + out["team_events"]["start_only"]
    total = sum(len(v) for v in ref_b.values())
    out["start_only_rows"] = n_start
    out["total_rows"] = total
    out["rest_rows"] = total - n_start
    print(json.dumps(out, indent=1, default=dict))
    with open(f"{OUT}/derivable.json", "w") as f:
        json.dump(out, f, indent=1, default=dict)


if __name__ == "__main__":
    main()
