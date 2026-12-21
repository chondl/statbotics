"""The starting data and the empty state (the match-day rehearsal's design, "The starting data
and the empty state"), run as `python -m matchday.setup` under the account
`statbotics-matchday-setup`.

Signatures only (step 0); unit E writes the bodies.
"""
from dataclasses import dataclass
from typing import Any, List


@dataclass(frozen=True)
class Buckets:
    """The three rehearsal buckets, each a bucket object (google-cloud-storage's `Bucket`
    surface for `rehearsal`, the R2 client's for `site` and `private`; the suite's fakes in
    tests) with its name. Every name must be one of `matchday.env`'s
    `MATCHDAY_GCS_BUCKET`, `MATCHDAY_R2_BUCKET`, `MATCHDAY_R2_PRIVATE_BUCKET`."""

    rehearsal: Any
    site: Any
    private: Any


def copy_list(production: Any, first_season: int, current_season: int) -> List[str]:
    """The objects of production's bucket a cycle of `current_season` reads for the seasons
    before it: their tables and table indexes, `state/records/{year}`, the marker
    `state/records_all_time_started`."""
    raise NotImplementedError("unit E")


def empty(buckets: Buckets, keep: List[str]) -> None:
    """Deletes every object of the rehearsal bucket not in `keep` (the copy's list) and every
    object of the two rehearsal R2 buckets. Refuses, before deleting anything, any bucket
    whose name is not the one `matchday.env` gives for its place."""
    raise NotImplementedError("unit E")


def copy(production: Any, rehearsal: Any) -> List[str]:
    """Copies from production's bucket to the rehearsal bucket every object on the copy's
    list that differs, then writes `manifest.json` with those seasons' entries alone and
    `trailing_year` null. Returns the names copied."""
    raise NotImplementedError("unit E")
