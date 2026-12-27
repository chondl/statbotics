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
    300 s less the page's 60 s and the purge's 5 s). ``upload_workers``: the puts the
    upload process makes at a time (`uploads.py`). ``row_batch_rows``, ``row_pause_s``: the
    rows writer's batches and the pause after each (`rows.py`)."""

    cycle_s: float = 30
    near_days: float = 7
    mid_days: float = 60
    mid_s: float = 300
    far_s: float = 1800
    ended_s: float = 300
    lease_s: float = 60
    renew_s: float = 10
    blind_s: float = 145
    cycle_lines_per_day: int = 2880
    grant: str = GRANT_STARTER
    rows_behind_s: float = 270
    files_behind_s: float = 235
    upload_workers: int = 128
    row_batch_rows: int = 500
    row_pause_s: float = 0.05
    # The most a cycle waits for the writers before reading the records again
    # (`Watcher._quiet_records`): under the rule `watch-day`'s 145 s without a cycle's
    # checkpoint. Past it the read again waits for the next cycle and the cycle hands nothing
    # over meanwhile. How long a real drain takes at a switch is not yet measured (the switch
    # rehearsal prints each cycle's `read_again_s`).
    read_again_wait_s: float = 120

    def __post_init__(self) -> None:
        # The right is renewed from its own thread every renew_s and a write starts only
        # with more than half the lease left (src/watcher/grant.py): renewal at most a
        # third of the lease keeps writes going through one unanswered renewal and more.
        if self.renew_s * 3 > self.lease_s:
            raise settings.BadSetting(
                f"WATCHER_RENEW_S: {self.renew_s:g} is more than a third of WATCHER_LEASE_S ({self.lease_s:g})"
            )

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
            upload_workers=int(w("WATCHER_UPLOAD_WORKERS")),
            row_batch_rows=int(w("WATCHER_ROW_BATCH_ROWS")),
            row_pause_s=w("WATCHER_ROW_PAUSE_S"),
        )
