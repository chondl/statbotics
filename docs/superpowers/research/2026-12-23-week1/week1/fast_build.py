"""Faster row builds, checked byte for byte against the pipeline's own rows.

Reads data/state.pkl (week 1 at B) and rebuilds every changed row of B with:
  base     rows.build_some, as built (the reference)
  enc      the same steps, every JSON encoding by orjson (answer body, board rows, row hash)
  enc+     enc, and the matches' stored model made once (shared by the row and its boards)
Prints per-table time per row and whether every (cols, body, h) equals the reference.
Also: each encoder alone on the reference bodies (parse, re-encode, compare)."""
import json
import math
import os
import pickle
import sys
import time

OUT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.getcwd())
os.environ.setdefault("PROD", "False")

import orjson  # noqa: E402

from src.db.models import Match  # noqa: E402
from src.db.models.match import MatchORM  # noqa: E402
from src.db_duckdb.schema import SPECS, columns, from_row, to_row  # noqa: E402
from src.row_store import boards, rows as rs  # noqa: E402
from src.row_store.answer import _ANSWER  # noqa: E402
from src.row_store.rows import Row, _stored, _typed  # noqa: E402

OPT = orjson.OPT_NON_STR_KEYS


def has_nonfinite(o):
    if isinstance(o, float):
        return not math.isfinite(o)
    if isinstance(o, dict):
        return any(has_nonfinite(v) for v in o.values())
    if isinstance(o, (list, tuple)):
        return any(has_nonfinite(v) for v in o)
    return False


def oj(o, sort=False):
    return orjson.dumps(o, option=OPT | (orjson.OPT_SORT_KEYS if sort else 0)).decode()


def row_hash_fast(order, cols, body):
    import hashlib

    text = order + "\x1f" + oj(cols, sort=True) + "\x1f" + body
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def answer_fast(model):
    # the route's steps without pydantic and starlette: to_dict, then one encoder
    d = model.to_dict()
    return oj(_ANSWER.dump_python(d, mode="json"))


def answer_fast2(model):
    return oj(model.to_dict())


def row_fast(table, cols, obj, year, answer):
    model_cls = SPECS[table][0]
    values = {name: _typed(kind, v) for (name, kind, _), v in zip(cols, to_row(obj, cols))}
    model = from_row(model_cls, cols, values)
    stored = {name: _stored(kind, values[name]) for name, kind, _ in cols}
    if table == "year":
        rest = {name: v for name, v in stored.items() if name != "year"}
        stored = {"year": stored["year"], "cols": json.dumps(rest, allow_nan=False)}
    pk = model.pk()
    order = pk if year is None else f"{year:04d}\t{pk}"
    body = answer(model)
    return Row(k=pk, ord=order, cols=stored, h=row_hash_fast(order, stored, body), body=body), model


def board_fast(year, events, m, stored, order, offered, cols):
    from src.row_store.boards import BOARDS, _order_key, _sort_values, match_record_row

    if m.status != boards.MatchStatus.COMPLETED:
        return {"order_key": None, **{f"nb_{b}": None for b in BOARDS}, "board_rows": None}
    values = _sort_values(stored, year)
    event = events[m.event]
    rws = {b: match_record_row(b, stored, event, year) for b in offered if values[b] is not None}
    return {"order_key": _order_key(order[m.key]), **{f"nb_{b}": values[b] for b in BOARDS},
            "board_rows": oj(rws)}


def build_fast(year, table, objects, objs, order, answer, share_model):
    cols = columns(SPECS[table][1])
    out = {}
    if table != "matches":
        for o in objects:
            r, _ = row_fast(table, cols, o, year, answer)
            out[r.k] = r
        return out
    offered = boards.offered_boards(year)
    mcols = columns(MatchORM)
    for o in objects:
        r, model = row_fast(table, cols, o, year, answer)
        stored = model if share_model else boards.stored_model(Match, mcols, o)
        extra = board_fast(year, objs[2], o, stored, order, offered, mcols)
        c = {**r.cols, **extra}
        out[r.k] = Row(k=r.k, ord=r.ord, cols=c, h=row_hash_fast(r.ord, c, r.body), body=r.body)
    return out


def main():
    state = pickle.load(open(f"{OUT}/data/state.pkl", "rb"))
    teams_b, objs_b = state["b"]
    rows = pickle.load(open(f"{OUT}/data/rows.pkl", "rb"))
    ref_b = rows["b"]
    year = objs_b[0].year
    order = boards.season_order(year, objs_b)
    res = {}
    # each encoder on the reference bodies
    enc = {"orjson": 0, "pydantic_to_json": 0, "json": 0, "n": 0}
    t_enc = {"orjson": 0.0, "pydantic_to_json": 0.0, "json": 0.0}
    for table, rws in ref_b.items():
        for k, (cols, body, h) in rws.items():
            o = json.loads(body)
            enc["n"] += 1
            t = time.perf_counter()
            a = oj(o)
            t_enc["orjson"] += time.perf_counter() - t
            enc["orjson"] += a == body
            t = time.perf_counter()
            b = _ANSWER.dump_json(o).decode()
            t_enc["pydantic_to_json"] += time.perf_counter() - t
            enc["pydantic_to_json"] += b == body
            t = time.perf_counter()
            c = json.dumps(o, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            t_enc["json"] += time.perf_counter() - t
            enc["json"] += c == body
    res["encoders_on_reference_bodies"] = {"identical": enc, "seconds": {k: round(v, 3) for k, v in t_enc.items()}}
    print(res, flush=True)
    # first differing example for orjson, if any
    for table, rws in ref_b.items():
        for k, (cols, body, h) in rws.items():
            a = oj(json.loads(body))
            if a != body:
                i = next(i for i in range(min(len(a), len(body))) if a[i] != body[i])
                res["orjson_first_difference"] = {"table": table, "k": k, "ref": body[max(0, i - 60): i + 40],
                                                  "orjson": a[max(0, i - 60): i + 40]}
                break
        if "orjson_first_difference" in res:
            break

    variants = {
        "base": None,
        "enc_pydantic_dump": (answer_fast, False),
        "enc_orjson_only": (answer_fast2, False),
        "enc_orjson_shared_model": (answer_fast2, True),
    }
    index = {t: rs.season_index(objs_b, t) for t in ("year", "events", "team_years", "team_events", "matches")}
    for name, v in [(n, v) for _ in range(3) for n, v in variants.items()]:
        per = {}
        same_all = True
        for table, rws in ref_b.items():
            if table == "teams" or not rws:
                continue
            objects = [index[table][k] for k in rws]
            t = time.process_time()
            if v is None:
                got = rs.build_some(year, table, objects, objs_b, order if table == "matches" else None)
            else:
                got = build_fast(year, table, objects, objs_b, order, v[0], v[1])
            s = time.process_time() - t
            if name in res and table in res[name]["tables"]:
                s = min(s, res[name]["tables"][table]["s"])
            same = sum(1 for k, (cols, body, h) in rws.items()
                       if got[k].body == body and got[k].h == h and got[k].cols == cols)
            same_all &= same == len(rws)
            per[table] = {"rows": len(rws), "s": round(s, 3), "ms_per_row": round(1000 * s / len(rws), 3),
                          "identical": same}
        tot = sum(p["s"] for p in per.values())
        n = sum(p["rows"] for p in per.values())
        res[name] = {"tables": per, "total_s": round(tot, 2), "ms_per_row": round(1000 * tot / n, 3),
                     "all_identical": same_all}
        print(name, json.dumps(res[name]), flush=True)
    # the NaN guard's cost, on the dicts
    t = time.perf_counter()
    for table, rws in ref_b.items():
        for k in rws:
            pass
    ms = [index["matches"][k].to_dict() for k in list(ref_b["matches"])[:2000]]
    t = time.perf_counter()
    for d in ms:
        has_nonfinite(d)
    res["nan_guard_ms_per_match"] = round(1000 * (time.perf_counter() - t) / len(ms), 4)
    res["load"] = os.getloadavg()
    with open(f"{OUT}/fast_build.json", "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res)[:3000])


if __name__ == "__main__":
    main()
