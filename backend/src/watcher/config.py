"""The watcher's settings (the design's details, "Interfaces between the units").

The intervals are `settings.WATCHER_TUNABLES`, read through `settings.watcher_setting`
(unit 3's; `python3 -m src.settings --check watcher` checks them). Tests build `Settings`
directly with small intervals, so no test waits out a production interval.

Three settings the watcher adds, each required with no default where it is read:
``WATCHER_GRANT`` (``starter``: the write right from the grant, purges through it;
``none``: the plain process, one watcher alone, which holds the right itself and purges
nothing), ``WATCHER_INSTANCE`` (the instance's id as the grant named it, with
``starter``) and ``WATCHER_DATA_URL`` (the data address the purge names, with
``starter``).
"""

from dataclasses import dataclass

from src import settings

# The grant answers the container at this intercepted host (units 4 and 6).
STARTER_URL = "http://starter.internal"
# The container answers the grant on this port.
PORT = 8080

GRANT_STARTER = "starter"
GRANT_NONE = "none"


@dataclass(frozen=True)
class Settings:
    """``cycle_s``: a cycle starts this long after the one before began, or when it ends
    if later. ``near_days``, ``mid_days``: the asking tiers' edges. ``mid_s``, ``far_s``,
    ``ended_s``: how often the slower tiers are asked. ``lease_s``, ``renew_s``: the write
    right's hold and its renewal. ``blind_s``: an event whose asks all failed this long is
    ``watcher-blind``. ``cycle_lines_per_day``: the cycle lines' own ceiling. The two
    deadlines of ``watcher-behind`` are the design's (300 s less the API Worker's 30 s;
    300 s less the page's 60 s and the purge's 5 s)."""

    cycle_s: float = 30
    near_days: float = 7
    mid_days: float = 60
    mid_s: float = 300
    far_s: float = 1800
    ended_s: float = 300
    lease_s: float = 30
    renew_s: float = 10
    blind_s: float = 145
    cycle_lines_per_day: int = 2880
    grant: str = GRANT_STARTER
    rows_behind_s: float = 270
    files_behind_s: float = 235

    @classmethod
    def from_environment(cls) -> "Settings":
        mode = settings.required("WATCHER_GRANT")
        if mode not in (GRANT_STARTER, GRANT_NONE):
            raise settings.BadSetting(f"WATCHER_GRANT: {mode!r} is not {GRANT_STARTER!r} or {GRANT_NONE!r}")
        w = settings.watcher_setting
        return cls(
            cycle_s=w("WATCHER_CYCLE_S"),
            near_days=w("WATCHER_NEAR_DAYS"),
            mid_days=w("WATCHER_MID_DAYS"),
            mid_s=w("WATCHER_MID_S"),
            far_s=w("WATCHER_FAR_S"),
            ended_s=w("WATCHER_ENDED_S"),
            lease_s=w("WATCHER_LEASE_S"),
            renew_s=w("WATCHER_RENEW_S"),
            blind_s=w("WATCHER_BLIND_S"),
            cycle_lines_per_day=int(w("WATCHER_CYCLE_LINES_PER_DAY")),
            grant=mode,
        )
