"""The return job: what the watcher wrote that the tick reads, copied into Google's storage on
the way back (the watcher-in-production plan, interface 5; the design details, "The way back,
as steps", step 2; the contract ``tests/data/watcher_production_contract.json``,
``jobs.return``).

``python -m src.watcher.return_to_tick``, the Cloud Run job ``statbotics-return`` (the
release's image, the reprocess job's settings), source ``writer-switch-jobs``.

**Its permission.** It reads the switch record first and runs only from ``returning`` at step
``starter-removed``: the starter and its containers are gone, so no watcher writes the
private bucket any more, and ``writer-switch`` takes this step only when a watcher wrote the
index (``index_last_written_by: watcher``). Any other record: the line ``RETURN refused: …``
and exit 3, having written nothing. A record that does not parse ends the job
(``writer_state.BadRecord``).

**What it copies:**

- every object under ``state/row_store/main/`` (the watcher's last-sent records, newer than
  Google's) from the private bucket to the same keys in Google's storage (``no-store``,
  conditional on the generation read just before), so the tick's next publish sends only what
  differs from what the row store holds; the ledger ``owed.json`` is not copied
  (`return_ledger`): left as the tick left it when no watcher cycle finished after the
  adoption, else written without the entries that cycle proved paid (the live seasons' and the
  teams'), a past season's kept with its debt counted from the return;
- each past season's record summary the watcher holds (``watcher/records/{year}``) to
  ``state/records/{year}``, from which the tick's publishes rebuild the All time pair, so the
  corrections made under the watcher stay in it;
- each past season's tables the watcher holds (``watcher/parquet/{year}/{table}.parquet``,
  installed from a past-season run since the switch) that differ from the tables
  ``manifest.json`` names, each under its versioned key, and the index header's epochs
  (``watcher/index_header.json``'s ``hist_epochs``, the higher of the two), in one
  ``manifest.json`` write through ``storage.update_manifest``, which marks the chained
  current-season render due when a season's team years changed, as ``parquet.write_parquet``
  does, and retires in it a trailing season the watcher retired (its window close installed:
  no trailing year, no entry of the season but its tables), so the resumed tick closes no
  season a second time. The past seasons are those of the watcher's own index
  (``watcher/manifest.json``'s ``trailing_year``), never the clock's. A table the watcher
  holds as Google's index names it is not written. That write
  leaves the index pages read (``manifest.bin``, its team parts, the live copies) as the
  watcher wrote it (``update_manifest(..., index=False)``): built from Google's index, it
  would name every live season's files as at the switch until the tick's full cycle, which
  publishes the tick's own.

Nothing is restored: every file Google's index names is still in R2, since nothing deletes
superseded files before G1. One line per object, ``RETURN <key> written|unchanged
bytes=<n>`` (the table's logical path, and ``manifest.json``). Every failure raises.

Not refused under ``WATCHER_RUNS=starter``: a put-back of a failed W2 runs it with that
setting, and it writes only what the tick reads after the way back.
"""

import json
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from src import failures, writer_state
from src.google import site_store, state_objects, storage
from src.google.publish import Manifest, content_hash, versioned_key
from src.watcher import adopt, seed_copy, store

SOURCE = adopt.SOURCE  # its own source, which the drain does not hold (adopt.py)
REFUSED_EXIT = 3
ALLOWED: Tuple[Dict[str, str], ...] = ({"writer": "returning", "step": "starter-removed"},)


class NothingToReturn(Exception):
    """The private bucket lacks what a watcher always leaves (the row store's records, the
    index header), or Google's storage its index: never returned as empty."""


def permitted(record: Dict[str, Any]) -> bool:
    return any(all(record[k] == v for k, v in allowed.items()) for allowed in ALLOWED)


def refusal(record: Dict[str, Any]) -> str:
    return f"RETURN refused: the switch record is {record['writer']} {record['step']}"


def line(key: str, written: bool, size: int) -> None:
    print(f"RETURN {key} {'written' if written else 'unchanged'} bytes={size}")


def _private(key: str) -> bytes:
    got = store.read(key)
    if got is None:
        raise NothingToReturn(f"{key}: listed in the private bucket, then not there")
    return got.body


def _last_finished(source: str) -> Optional[datetime]:
    """A source's record's `last_finished` in the private bucket, or None."""
    got = store.read(f"failures/{source}.json")
    if got is None:
        return None
    at = json.loads(got.body).get("last_finished")
    return None if at is None else datetime.fromisoformat(at.replace("Z", "+00:00"))


def watcher_cycled_since_adoption() -> bool:
    """Whether a watcher cycle finished after the adoption: the source `watcher`'s
    `last_finished` (each cycle's checkpoint, `Run.checkpoint`) no earlier than the adoption's
    own (its run record, `writer-switch-jobs`, which the return job's run has not yet ended).
    The return job runs only from a step after the adoption finished, so a missing adoption
    record is raised."""
    adopted = _last_finished(adopt.SOURCE)
    if adopted is None:
        raise NothingToReturn(f"failures/{adopt.SOURCE}.json holds no finished adoption")
    cycled = _last_finished("watcher")
    return cycled is not None and cycled >= adopted


def return_ledger(bucket: Any, index: Manifest) -> None:
    """The row store's ledger the tick resumes with (the review of pull request 207, M2). The
    adoption copied the tick's of the switch, and nothing wrote it since: the watcher keeps no
    ledger. With no watcher cycle finished since the adoption, no watcher sent a row: Google's
    ledger is left as the tick left it. After one, that cycle sent every row of each season the
    watcher computes (the current season and the trailing season its index names) and of the
    teams whose bytes differ from the adopted records, which proves those entries paid; the
    records returned beside the ledger hold them. A past season's entry no watcher pays is kept,
    its debt counted from now, so the daily sweep pays it and the 26 h rule still stands behind
    it, without its being judged at once as owed since the switch."""
    from src import constants
    from src.row_store import send
    from src.row_store.record import SCHEMA, owed_key

    key = owed_key("main")
    if not watcher_cycled_since_adoption():
        print(f"RETURN {key} unchanged (the tick's own: no watcher cycle finished since the adoption)")
        return
    raw = store.read(key)
    adopted = {} if raw is None else json.loads(raw.body)["owed"]
    live = {str(constants.CURR_YEAR), "teams"} | ({str(index.trailing_year)} if index.trailing_year else set())
    now = send._now()  # the ledger's own clock
    kept = {e: dict(v, since=now, changed_since=None if v.get("changed_since") is None else now)
            for e, v in sorted(adopted.items()) if e not in live}
    body = json.dumps({"schema": SCHEMA, "owed": kept}, separators=(",", ":")).encode("utf-8")
    got = state_objects.read(bucket, key)
    if got is not None and got[0] == body:
        line(key, False, len(body))
        return
    state_objects.upload(bucket, key, body, "application/json", if_generation_match=0 if got is None else got[1])
    line(key, True, len(body))


def return_records(bucket: Any) -> None:
    keys = [k for k, _ in site_store.private().list(adopt.ROW_STORE_PREFIX)]
    if not keys:
        raise NothingToReturn(f"the private bucket holds nothing under {adopt.ROW_STORE_PREFIX}")
    from src.row_store.record import owed_key

    for key in sorted(set(keys) - {owed_key("main")}):
        body = _private(key)
        got = state_objects.read(bucket, key)
        if got is not None and got[0] == body:
            line(key, False, len(body))
            continue
        state_objects.upload(bucket, key, body, "application/json",
                             if_generation_match=0 if got is None else got[1])
        line(key, True, len(body))


def watcher_index() -> Manifest:
    """The index the watcher last wrote (its manifest object, ``watcher/manifest.json``), whose
    ``trailing_year`` says which seasons are past (``seed_copy.past_seasons``): the one source,
    as at the adoption."""
    got = store.read(adopt.MANIFEST_KEY)
    if got is None:
        raise NothingToReturn(f"the private bucket holds no {adopt.MANIFEST_KEY}")
    return Manifest.from_json(got.body)


def _tables(index: Manifest) -> List[Tuple[str, bytes]]:
    """(logical path, bytes) of each past season's table the watcher holds, in key order."""
    from src.google import parquet

    out: List[Tuple[str, bytes]] = []
    for year in seed_copy.past_seasons(index):
        prefix = f"watcher/parquet/{year}/"
        for key, _ in site_store.private().list(prefix):
            table = key[len(prefix):-len(".parquet")]
            out.append((parquet.parquet_logical(year, table), _private(key)))
    return out


def return_tables_and_epochs(bucket: Any, index: Manifest) -> None:
    from src.google.storage import IMMUTABLE_CACHE
    from src.google.year_path import year_from_path

    manifest = storage.read_manifest(bucket)
    if manifest is None:
        raise NothingToReturn("Google's storage holds no manifest.json")
    raw = store.read(seed_copy.INDEX_HEADER_KEY)
    if raw is None:
        raise NothingToReturn(f"the private bucket holds no {seed_copy.INDEX_HEADER_KEY}")
    epochs = {str(y): int(e) for y, e in json.loads(raw.body)["hist_epochs"].items()}
    updates: Dict[str, str] = {}
    for logical, body in _tables(index):
        digest = content_hash(body)
        if manifest.hash_for(logical) == digest:
            line(logical, False, len(body))
            continue
        key = versioned_key(logical, digest)
        blob = bucket.blob(key)
        blob.cache_control = IMMUTABLE_CACHE
        blob.upload_from_string(body, "application/octet-stream")
        updates[logical] = key
        line(logical, True, len(body))
    raised = {y: e for y, e in epochs.items() if e > max(manifest.hist_epochs.get(y, 0), manifest.hist_epoch)}
    # A trailing season the watcher retired (its window close's result installed: the
    # watcher's index names no trailing year where Google's still does) is retired in Google's
    # index too, as the tick's window close retires it in its manifest write: no trailing year
    # or windows, no entry of the season but its tables. So the resumed tick has no close left
    # to run (``data_main.close_needed``) and the season is closed once.
    retired = manifest.trailing_year if index.trailing_year is None else None
    if not updates and not raised and retired is None:
        line("manifest.json", False, len(manifest.to_json()))
        return
    chain = any(logical.endswith("/team_years.parquet") for logical in updates)

    def mutate(m: Manifest) -> None:
        m.blobs.update(updates)
        for y, e in raised.items():
            m.hist_epochs[y] = max(m.hist_epochs.get(y, 0), e)
        if chain:
            m.chain_pending = True
        if retired is not None:
            for k in [k for k in m.blobs if year_from_path(k) == retired and not k.startswith("parquet/")]:
                del m.blobs[k]
            m.render_failed = [p for p in m.render_failed if year_from_path(p) != retired]
            m.trailing_year = None
            m.trailing_windows = {}

    # Google's index only: the index pages read (manifest.bin, its team parts, the live
    # copies) stays the watcher's, newer than this one, until the tick's full cycle publishes
    # its own; written from this one, pages would read every live season as at the switch.
    written = storage.update_manifest(mutate, bucket, index=False)
    line("manifest.json", True, len(written.to_json()))


def return_summaries(bucket: Any, index: Manifest) -> None:
    """Each past season's record summary the watcher holds (``watcher/records/{year}``, renewed
    by every past-season result it installed) to Google's ``state/records/{year}``, which the
    tick rebuilds the All time pair from, conditional on the generation read just before."""
    from src.site.records_files import summary_key

    for year in seed_copy.past_seasons(index):
        got_private = store.read(seed_copy.records_key(year))
        if got_private is None:
            continue  # a season with no record summary (none since the records began)
        body, key = got_private.body, summary_key(year)
        got = state_objects.read(bucket, key)
        if got is not None and got[0] == body:
            line(key, False, len(body))
            continue
        state_objects.upload(bucket, key, body, "application/octet-stream",
                             if_generation_match=0 if got is None else got[1])
        line(key, True, len(body))


def return_to_tick() -> None:
    bucket = storage._bucket()
    index = watcher_index()
    return_records(bucket)
    return_ledger(bucket, index)
    return_summaries(bucket, index)
    return_tables_and_epochs(bucket, index)


def main() -> None:
    record, _ = writer_state.read(site_store.private())
    if not permitted(record):
        print(refusal(record))
        sys.exit(REFUSED_EXIT)
    from src.failures import sentry

    sentry.init()
    with failures.run(SOURCE, long=True):
        return_to_tick()


if __name__ == "__main__":
    main()
