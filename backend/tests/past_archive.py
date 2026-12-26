"""A small planted TBA cache archive of season 2025, in production's own form: made by the
pipeline's packer (`src.tba.cache.pack_archive`) from pickles written by its own cache writer
(`src.tba.utils.dump_cache`), so the past-season recorder (`matchday.record_past`) is tested
against the format production writes, not a copy of it.

Two events: 2025aaa (district 2025xx, a season event, one qualification match scored and
never posted, as many 2025 matches are) and 2025bbb (no district, an offseason event).
"""
import json
from pathlib import Path
from typing import Any, Dict, Iterable

import src.tba.cache as tba_cache
from src.tba.utils import dump_cache

SEASON = 2025
LAST_VALIDATED = "2026-12-20T08:00:00Z"


def _match(key: str, event: str, red: int, blue: int, posted: Any) -> Dict[str, Any]:
    return {
        "key": key, "event_key": event, "comp_level": "qm", "set_number": 1, "match_number": 1,
        "alliances": {"red": {"score": red, "team_keys": ["frc1", "frc2", "frc3"]},
                      "blue": {"score": blue, "team_keys": ["frc4", "frc5", "frc6"]}},
        "winning_alliance": "red" if red > blue else "blue", "time": 1741356000, "actual_time": 1741356100,
        "predicted_time": 1741356000, "post_result_time": posted, "score_breakdown": None, "videos": [],
    }


def answers() -> Dict[str, Any]:
    """Every path a past-season run's ingest asks for the planted season, with its answer (the
    parsed JSON, as the cache keeps it)."""
    events = [
        {"key": "2025aaa", "year": 2025, "name": "Planted Regional", "event_type": 2,
         "district": {"key": "2025xx", "abbreviation": "xx", "year": 2025}, "start_date": "2025-03-06",
         "end_date": "2025-03-08", "timezone": "America/Chicago", "playoff_type": 10, "week": 1},
        {"key": "2025bbb", "year": 2025, "name": "Planted Offseason", "event_type": 99, "district": None,
         "start_date": "2025-10-04", "end_date": "2025-10-04", "timezone": "America/Los_Angeles",
         "playoff_type": None, "week": None},
    ]
    teams = [{"key": f"frc{n}", "team_number": n, "name": f"Team {n}"} for n in range(1, 7)]
    out: Dict[str, Any] = {
        "events/2025": events,
        "districts/2025": [{"key": "2025xx", "abbreviation": "xx", "year": 2025, "display_name": "Planted"}],
        "district/2025xx/teams": teams,
        # Scored, never posted: the current season's rules could not place it (`timeline.Unposted`).
        "event/2025aaa/matches": [_match("2025aaa_qm1", "2025aaa", 50, 40, None)],
        "event/2025aaa/rankings": {"rankings": [], "sort_order_info": [], "extra_stats_info": []},
        "event/2025aaa/alliances": [{"name": "Alliance 1", "picks": ["frc1", "frc2", "frc3"]}],
        "event/2025aaa/teams/simple": teams,
        "event/2025bbb/matches": [_match("2025bbb_qm1", "2025bbb", 10, 20, 1759600000)],
        "event/2025bbb/rankings": None,
        "event/2025bbb/alliances": None,
        "event/2025bbb/teams/simple": teams[:3],
    }
    return out


def pack(root: Path, held: Dict[str, Any], leave_out: Iterable[str] = ()) -> bytes:
    """The season's archive as production's cache packs it, holding `held` but `leave_out`."""
    left = set(leave_out)
    for url, data in held.items():
        if url in left:
            continue
        assert dump_cache(str(root / url), data)
        tba_cache._manifest[url] = {"etag": f'W/"{url}"', "last_validated": LAST_VALIDATED}
    return tba_cache.pack_archive(str(SEASON), str(root))


def body(data: Any) -> bytes:
    """The body the recorder writes for an answer (`record_past.body_of`)."""
    return json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
