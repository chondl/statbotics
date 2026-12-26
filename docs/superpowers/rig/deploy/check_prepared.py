#!/usr/bin/env python3
"""Check that the data address holds every file this build's pages read.

Read-only: GET and HEAD requests at the data address, nothing else. The files to check
come from the declared list of prepared files (`backend/tests/data/prepared_files.json`),
resolved as a page resolves them from the index `manifest.bin`:

  * every file the list names, for every season it is listed for (current, trailing,
    past) and every team part start: among them the 11 icon files and the 11 sheet
    indexes of every season (2021 has none), the home files, Noteworthy, Upcoming, the
    record files of every season and of All time, and the Events order files of every
    season but the current one (`team_to_events/{year}`; `event_places/{year}` from its
    entry's `first_season`, 2012);
  * each sheet index's sheet image, for the copy of the index Cloudflare serves and for
    R2's own copy past the cache (a query string Cloudflare has not seen answers MISS,
    seen Tue 12-15), the image asked for past the cache as well;
  * for every team `teams/all` lists, its `team/{n}` in its team part file, and for every
    event `events/all` lists in a live season, its `event/{key}` in the index: presence
    read from the index and the team part files, with no request per entity, plus a
    sample of SAMPLE entity files (team, event, team season) read whole;
  * that every file a page judges by its own windows carries them (`unsettled`), read
    whole: the home files, `team_to_events` and All time's record files, and each live season's season
    list, top-100 file, season parts, Noteworthy file, record files, Events order files and
    its sampled team-year files (without them a page reads the file as missing); a past
    season's record files and Events order files are settled and asked for with HEAD only;
  * for each unsettled event of a live season, its live copy; for one settled event, that
    its live address answers 404 twice (the second answer's `cf-cache-status` is printed);
  * the season-file design's files, read whole: every season's season figures file
    (`season_figures/{year}`, a live season's at its live copy, a past season's under its
    epoch) and each live season's 11 team figures parts, each decoding, a part holding its
    own season and range; for each sampled event file of a past season, its `year` is the
    season figures file's and the file's table gives every team event's stored `epa.norm`
    (applied and rounded as the pipeline computes it; past seasons' files keep these fields,
    so this stays after the live seasons' files lose them); and each sampled `team/{n}`
    holds every field of its row of each season but the current one (the row keys of the
    shapes file, `backend/tests/data/season_file_shapes.json`).
  * each live season's season figures file as this index names it (its versioned key, so the
    pair is one publish's) names, in `event_digests`, every event file of the season the index
    names by the digest the index names it by (the end of its versioned key): a page joins an
    event file only with the season figures file naming its digest (the season-file design's
    Choice 3). A miss names the file and up to five events with both digests. A file naming
    no `event_digests` (written before the writers that add them) is printed with the publish
    that writes them, not a miss: this release's pages join only event files without the old
    fields, which only those writers write.
  * a declared entry with `until_marker` (both season-file families until ship 2): while the
    marker (`state/season_figures_filled`, written by the fill once every season's file is
    there; `backend/src/site/season_figures_fill.py`) answers 404 at the data address, no past
    season's file of the entry is required (the fill, which writes them, runs on ship 1's
    image), and a live season's is required once the index names any file of the entry for
    that season (the season's first publish by ship 1's writers names them all; until then a
    line says which seasons wait). From the marker on, every one is required. A marker that
    answers neither 200 nor 404 is a miss, and the entry is then required whole.

With `--only PATH` (repeatable) it checks only those declared entries, after the index and
any marker they name: `pages-precondition`, the ship's check before anything changes that the
files a release's pages read first are there (DEPLOY.md, "The season-file ships").

It fails on what it cannot judge: an event with unreadable dates is a miss, and an index
without `hist_epoch` is a miss (no past season's file is resolved by a guessed epoch).
Prints one line per miss; the last line is `check-prepared: ok (N files)` or
`check-prepared: N misses`, and the exit status is 1 on any miss.

Reads go through `http_reads.Reader`: paced (`--rate` reads a second at most, `--workers` at
once), and a read that times out or answers 429/5xx is tried again (`--tries` in all, after
the waits `--waits`), so one slow read does not fail the check, while an absent file answers
404 at its first try and is a miss. A file that gives no answer at its last try stops the
check: `check-prepared: failed: <url>: no answer after N tries, timed out each time (…)`. A
file that does not decode stops it too, naming the file. The line before the last counts the
reads, the requests sent, the retries and the slowest read. Usage:

  check_prepared.py --data-url https://data-statbotics.popcornpenguins.com --curr 2027

Stdlib only.
"""
import argparse
import bisect
import calendar
import json
import re
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import http_reads

TEAM_PART_STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]
FIRST_YEAR = 2002
NO_SEASON = {2021}  # no season was played
HOUR_MS = 3600 * 1000
SAMPLE = 20  # entity files read whole, spread over teams, events and team seasons
SAMPLE_TEAM = 254  # the team whose past seasons' team/{n}/{year} files join the sample
DECLARED_PATH = Path(__file__).resolve().parents[4] / "backend" / "tests" / "data" / "prepared_files.json"
SHAPES_PATH = DECLARED_PATH.parent / "season_file_shapes.json"
# The season-file design's files: read whole, each checked against its address.
FIGURES = re.compile(r"season_figures/(\d{4})|team_figures/(\d{4})\.part=(\d+)")
PAST_EVENT = re.compile(r"hist/\d+/event/((\d{4})\w+)")
DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
TEAM_SEASON = re.compile(r"team/(\d+)/(\d{4})")
FOR_EACH = {"listed_team": "{team}", "listed_event": "{event}"}
# The files a page judges by their own windows (F6.3) when their season is live, and the
# home files (always the current season's).
WINDOWED = re.compile(r"team_years/\d{4}(\.limit=100\.metric=epa|\.part=\d+)?|noteworthy_matches/\d{4}"
                      r"|team/\d+/\d{4}|records/\d{4}/(holders|matches|teams|teams_full|regions)"
                      r"|team_to_events/\d{4}|event_places/\d{4}")
# Files that carry their windows whatever the season: the home files and `team_to_events`
# (always the current season's) and All time's record files (yearless; the windows of
# every live season).
ALWAYS_WINDOWED = {"home/listing", "home/live", "team_to_events", "records/all/teams",
                   "records/all/teams_full"}


def load_declared(path):
    return json.loads(Path(path).read_text())


def team_row_keys(path=SHAPES_PATH):
    """The keys of a team's row of one season in `team/{n}` (`team_figures_row`)."""
    return json.loads(Path(path).read_text())["$defs"]["team_figures_row"]["required"]


def norm_epa(table, epa):
    """A team event's normalised EPA from its season's table, as the pipeline computes it:
    `norm_epa_from_table` (backend/src/models/epa/unitless.py), then `r()`
    (backend/src/utils/utils.py), the same operations in the same order."""
    quantiles, norms = table["epa"], table["norm"]
    i = bisect.bisect_left(quantiles, epa)
    if i == 0:
        value = norms[0]
    elif i == 101:
        value = norms[100]
    else:
        x0, x1, y0, y1 = quantiles[i - 1], quantiles[i], norms[i - 1], norms[i]
        value = y0 + (y1 - y0) * (epa - x0) / (x1 - x0)
    return int(value * 1 + 0.5) / 1


def day_ms(text):
    """00:00 UTC of a `YYYY-MM-DD` date in milliseconds, or None when it is not a real date."""
    m = DATE.fullmatch(text) if isinstance(text, str) else None
    if m is None:
        return None
    y, mo, d = (int(g) for g in m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= calendar.monthrange(y, mo)[1]):
        return None
    return int(datetime(y, mo, d, tzinfo=timezone.utc).timestamp() * 1000)


def event_window(start_date, end_date):
    """[from_ms, until_ms) of an event's unsettled window, or None for unreadable dates."""
    start, end = day_ms(start_date), day_ms(end_date)
    if start is None or end is None:
        return None
    return start - 14 * HOUR_MS, end + (24 + 12 + 48) * HOUR_MS


def trailing_close_ms(trailing_year):
    """Dec 28 00:00 America/Los_Angeles of the trailing season: 08:00 UTC (Pacific standard time)."""
    return int(datetime(trailing_year, 12, 28, 8, tzinfo=timezone.utc).timestamp() * 1000)


# The reads' settings (the measurements behind them: DEPLOY.md, "The checks inside make ship").
TRIES = 4
WAITS_S = "2,5,10"
TIMEOUT_S = 30.0
RATE = 100.0
WORKERS = 8


class Undecodable(Exception):
    """A file that answered but does not decode (zlib, then JSON); names the file."""


def decode(body, where="a file"):
    """The JSON a prepared file holds; one that does not decode raises Undecodable naming it."""
    try:
        return json.loads(zlib.decompress(body))
    except (zlib.error, ValueError) as e:
        raise Undecodable(f"{where} answered 200 but does not decode ({type(e).__name__}: {e})") from e


def said(status):
    """What an answer was, for a miss line: a passing fault at every try reads as such."""
    if status in http_reads.RETRY_STATUSES:
        return f"answers {status} at every try (a fault at Cloudflare or R2, not an absent file)"
    return f"answers {status}"


def spread(items, n):
    """At most n items, evenly spaced through the list."""
    if len(items) <= n:
        return list(items)
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def last_line(misses, judged):
    return f"check-prepared: {len(misses)} misses" if misses else f"check-prepared: ok ({judged} files)"


def check(get, data, curr, now_ms, declared, first_year=FIRST_YEAR, say=print, workers=WORKERS, sample=SAMPLE,
          row_keys=None, only=None):
    """Run every check; return (misses, the number of files judged present).

    `get(url, method)` answers (status, headers, body) or raises (http_reads.NoAnswer), which
    stops the check. Each miss is also printed through `say`. `row_keys`: the keys of a
    team's row of one season (`team_row_keys()` when not given). `only`: the declared paths
    to check, and nothing else (no team part files unless an entry resolves through them, no
    entity files, sample, sheets or live events); a path the list does not hold raises
    ValueError."""
    if row_keys is None:
        row_keys = team_row_keys()
    if only is not None:
        unknown = sorted(set(only) - {e["path"] for e in declared["files"]})
        if unknown:
            raise ValueError(f"not in the declared list: {', '.join(unknown)}")
    entries = [e for e in declared["files"] if only is None or e["path"] in only]
    misses = []
    judged = [0]

    def miss(where, why):
        misses.append(f"MISS {where}: {why}")
        say(misses[-1])

    def url(key):
        return f"{data}/{key}.bin"

    def past_cache(u):
        """The URL with a query no one else asks for, so Cloudflare answers from R2."""
        return f"{u}?origin={now_ms}"

    def ask(items, method):
        # A read that raises stops the check at once: the reads not yet started are dropped.
        pool = ThreadPoolExecutor(workers)
        try:
            return list(pool.map(lambda u: get(u, method), items))
        finally:
            pool.shutdown(cancel_futures=True)

    def want(urls, method="GET", status=200):
        """Ask for each URL in parallel; a miss for each answer that is not `status`."""
        answers = ask(urls, method)
        for u, (got, _, _) in zip(urls, answers):
            if got != status:
                miss(u, f"{said(got)}, want {status}")
            else:
                judged[0] += 1
        return answers

    status, _, body = get(url("manifest"))
    if status != 200:
        miss(url("manifest"), f"{said(status)}, want 200; nothing else can be checked")
        return misses, judged[0]
    judged[0] += 1
    index = decode(body, url("manifest"))
    blobs = index.get("blobs") or {}
    trailing = index.get("trailing_year")
    live_index = {curr} | ({int(trailing)} if trailing is not None else set())
    hist_epoch = index.get("hist_epoch")
    if not isinstance(hist_epoch, int):
        miss(url("manifest"), "names no hist_epoch; no past season's file can be resolved")
        hist_epoch = None

    def epoch(year):
        return max(int((index.get("hist_epochs") or {}).get(str(year), 0)), hist_epoch)

    seasons = [y for y in range(first_year, curr + 1) if y not in NO_SEASON]
    by_kind = {"current": [curr],
               "trailing": [int(trailing)] if trailing is not None else [],
               "past": [y for y in seasons if y not in live_index]}

    # Team part files: read once, each, for every team's presence.
    part_blobs = {}
    if only is None or any("team_part" in e["resolve"].values() for e in entries):
        part_keys = index.get("team_parts") or {}
        part_urls = [url(part_keys[str(s)]) for s in TEAM_PART_STARTS if str(s) in part_keys]
        for s in TEAM_PART_STARTS:
            if str(s) not in part_keys:
                miss(f"team part {s}", "not in the index")
        for u, (st, _, b) in zip(part_urls, want(part_urls)):
            if st == 200:
                part = decode(b, u)
                part_blobs[int(part["start"])] = part.get("blobs") or {}

    # A family a fill completes (`until_marker`): until the fill's marker is at the data
    # address, a past season's file is not required, and a live season's is required once
    # the index names any file of the entry for that season (its first publish by the
    # writers that write the family names them all). A marker that answers neither 200 nor
    # 404 is a miss, and the entry is then required whole.
    markers = {}  # marker key: whether it is there

    def marker_there(key):
        if key not in markers:
            st, _, _ = get(url(key))
            if st == 200:
                judged[0] += 1
            elif st != 404:
                miss(url(key), f"{said(st)}, want 200 or 404")
            markers[key] = st != 404
        return markers[key]

    def named_in_index(path, y):
        concrete = path.replace("{year}", str(y))
        if "{start}" in concrete:
            return any(concrete.replace("{start}", str(s)) in blobs for s in TEAM_PART_STARTS)
        return concrete in blobs

    def until_the_fill(entry, season_kind, years):
        """The seasons of `years` this entry is required of now."""
        marker = entry.get("until_marker")
        if marker is None or marker_there(marker):
            return years
        if season_kind == "past":
            not_required.setdefault((marker, entry["path"]), set()).add("past")
            return []
        waiting = [y for y in years if not named_in_index(entry["path"], y)]
        if waiting:
            not_required.setdefault((marker, entry["path"]), set()).update(waiting)
        return [y for y in years if y not in waiting]

    def say_not_required():
        for (marker, path), what in not_required.items():
            if "past" in what:
                say(f"{marker}: not written yet: {path} is not required of a past season")
            live = sorted(y for y in what if y != "past")
            if live:
                say(f"{marker}: not written yet: {path} is not required of "
                    f"{', '.join(map(str, live))}, not yet named by the index")

    not_required = {}  # (marker, declared path): the seasons not required ("past" for every past one)

    def team_start(n):
        return max(s for s in TEAM_PART_STARTS if s <= n % 65536)

    def resolve(path, kind, year):
        """(key, None), or (None, why) when the index cannot name it, or (None, None) to skip."""
        if kind == "fixed":
            return path, None
        if kind == "live":
            return f"live/{path}", None
        if kind == "hist":
            return (f"hist/{epoch(year)}/{path}", None) if hist_epoch is not None else (None, None)
        if kind in ("manifest", "live_while_unsettled"):
            return (blobs[path], None) if path in blobs else (None, "not in the index")
        if kind == "team_part":
            n = int(path.split("/")[1])
            key = part_blobs.get(team_start(n), {}).get(path)
            return (key, None) if key else (None, "not in its team part file")
        raise ValueError(f"unknown resolve kind {kind}")

    def needs_windows(path, year):
        """A file a page judges by its own windows: without them it is missing data."""
        return path in ALWAYS_WINDOWED or (year in live_index and WINDOWED.fullmatch(path) is not None)

    def republish(year):
        """The command whose publish writes a live season's files again: the current
        season's (and the yearless files', which every publish writes) or the trailing one's."""
        return "make reprocess-curr-year" if year is None or year == curr else f"make reprocess-year YEAR={year}"

    def has_windows(u, body, year):
        data = decode(body, u)
        if not isinstance(data, dict) or not isinstance(data.get("unsettled"), list):
            miss(u, "a live season's file without its windows (`unsettled`): pages read it as missing; "
                 f"a publish of its season writes them ({republish(year)})")

    def event_digests_agree(y, u, content):
        """Season `y`'s season figures file names every event file of `y` the index names, by
        the end of its versioned key. A file naming no `event_digests` was written before the
        writers that add them (the matching ship): this release's pages join only event files
        without the old fields, which only those writers write, so it is printed with the
        publish that writes them, not a miss."""
        named = content.get("event_digests") if isinstance(content, dict) else None
        if named is None:
            say(f"season_figures/{y}: names no event_digests yet (written before the writers that add them); "
                f"the season's next publish writes them ({republish(y)})")
            return
        if not isinstance(named, dict):
            miss(u, "`event_digests` is not a mapping of event key to digest")
            return
        indexed = {p[len("event/"):]: k.rsplit(".", 1)[-1] for p, k in blobs.items()
                   if p.startswith(f"event/{y}")}
        wrong = [f"event {e}: the file names {'none' if e not in named else repr(named[e])}, the index {d!r}"
                 for e, d in sorted(indexed.items()) if named.get(e) != d]
        if wrong:
            miss(u, f"{len(wrong)} of the {len(indexed)} event file(s) the index names are not named by the "
                 f"index's digest: " + "; ".join(wrong[:5]))
            return
        say(f"season_figures/{y}: names the index's digest of each of its {len(indexed)} event file(s)")

    # Every file of the declared list that is not one per listed entity.
    fixed_files, windowed_files, sheet_indexes, entity_entries, figures_files = [], [], [], [], []
    windowed_year = {}  # a windowed file's URL: its season (None for a yearless file)
    for entry in entries:
        path = entry["path"]
        if path == "manifest.json":
            continue  # the index, read above as manifest.bin
        if "{team}" in path or "{event}" in path:
            entity_entries.append(entry)
            continue
        for season_kind, kind in entry["resolve"].items():
            years = [None] if season_kind == "yearless" else by_kind[season_kind]
            # `first_season`: the file exists only from that season on (event_places, 2012).
            years = [y for y in years if y is None or y >= entry.get("first_season", first_year)]
            years = until_the_fill(entry, season_kind, years)
            for y in years:
                concrete = path.replace("{year}", str(y)) if y is not None else path
                starts = TEAM_PART_STARTS if "{start}" in concrete else [None]
                # From the trailing close instant the writers keep no live copy of the trailing
                # season (the clock rule, `desired_live_copies`), while the index names it
                # until window close: pages then read it through the index (`isLiveYearAt`).
                closed = season_kind == "trailing" and kind == "live" and now_ms >= trailing_close_ms(y)
                for s in starts:
                    p = concrete.replace("{start}", str(s)) if s is not None else concrete
                    key, why = resolve(p, "manifest" if closed else kind, y)
                    if why:
                        miss(p, why)
                    elif key and p.startswith("icon_sheets/"):
                        sheet_indexes.append(url(key))
                    elif key and FIGURES.fullmatch(p):
                        figures_files.append((url(key), p))
                    elif key and needs_windows(p, y):
                        windowed_files.append(url(key))
                        windowed_year[url(key)] = y
                    elif key:
                        fixed_files.append(url(key))
    say_not_required()
    want(fixed_files, method="HEAD")
    # Read whole, in one pass: the windowed files, then the season figures files and team
    # figures parts.
    figures_urls = [u for u, _ in figures_files]
    whole = want(windowed_files + figures_urls)
    for u, (st, _, b) in zip(windowed_files, whole):
        if st == 200:
            has_windows(u, b, windowed_year[u])

    # The season figures files and team figures parts: each must decode and hold what its
    # address names. Each season's figures file is kept for the sample below.
    season_figures = {}  # season: the file's content
    for (u, p), (st, _, b) in zip(figures_files, whole[len(windowed_files):]):
        if st != 200:
            continue
        content = decode(b, u)
        if not isinstance(content, dict):
            content = {}
        m = FIGURES.fullmatch(p)
        if m.group(1):
            table = content.get("norm_epa", "absent")
            whole = table is None or (isinstance(table, dict) and len(table.get("epa") or []) == 101
                                      and len(table.get("norm") or []) == 101)
            if "year" not in content or not whole:
                miss(u, "not a season figures file: want `year` and `norm_epa` (101 points, or null)")
                continue
            season_figures[int(m.group(1))] = content
        else:
            y, s = int(m.group(2)), int(m.group(3))
            held = (content.get("year"), content.get("start"))
            if held != (y, s) or not isinstance(content.get("teams"), dict):
                miss(u, f"holds season and range {held}, want ({y}, {s}) with its `teams`")
    if only is not None:
        return misses, judged[0]

    # Each live season's season figures file names each event file the index names by the
    # digest the index names it by: a page joins only such a pair (the season-file design's
    # Choice 3). The file read is the one this index names, so the pair is one publish's.
    # A season whose live copy was missing or malformed has its miss already.
    live_figures = sorted(y for y in season_figures if y in live_index)
    figures_keys = {}
    for y in live_figures:
        key = blobs.get(f"season_figures/{y}")
        if key is None:
            miss(f"season_figures/{y}", "not in the index; its event files' digests cannot be checked")
        else:
            figures_keys[y] = key
    figures_versions = list(figures_keys.items())
    for (y, key), (st, _, b) in zip(figures_versions, want([url(k) for _, k in figures_versions])):
        if st == 200:
            event_digests_agree(y, url(key), decode(b, url(key)))

    # Sheet indexes are read twice, each copy naming its sheet image: the copy Cloudflare
    # serves a visitor (cached up to a day, and a browser keeps it a day more) and R2's
    # own, past the cache. Every sheet either copy names must exist in R2, asked past the
    # cache too, so a cached image does not hide a deleted one.
    sheets = []
    for copies in (sheet_indexes, [past_cache(u) for u in sheet_indexes]):
        for u, (st, _, b) in zip(copies, want(copies)):
            if st != 200:
                continue
            name = decode(b, u).get("sheet")
            if not name:
                miss(u, "names no sheet")
                continue
            if past_cache(f"{data}/{name}.webp") not in sheets:
                sheets.append(past_cache(f"{data}/{name}.webp"))
    want(sheets, method="HEAD")

    # Listed teams and events: presence from the index and the team part files.
    def listed(path):
        key = blobs.get(path)
        if key is None:
            miss(path, "not in the index")
            return None
        st, _, b = get(url(key))
        if st != 200:
            miss(url(key), f"{said(st)}, want 200")
            return None
        judged[0] += 1
        return decode(b, url(key))

    teams = listed("teams/all")
    events = listed("events/all")
    team_keys, event_keys, season_keys, live_season_keys = [], [], [], {}
    if teams is not None:
        numbers = sorted({int(t["team"]) for t in teams})
        absent = []
        for n in numbers:
            key = part_blobs.get(team_start(n), {}).get(f"team/{n}")
            (team_keys.append(key) if key else absent.append(n))
        if absent:
            miss("team/{n}", f"{len(absent)} of {len(numbers)} listed team(s) have none in their "
                 "team part file, e.g. " + ", ".join(map(str, absent[:10])))
        judged[0] += len(team_keys)
        say(f"{len(numbers)} listed team(s), {len(team_keys)} with team/{{n}}")
    if events is not None:
        absent, past = [], 0
        for k in sorted(e["key"] for e in events):
            y = int(k[:4])
            if y not in seasons:
                continue
            if y in live_index:
                key = blobs.get(f"event/{k}")
                (event_keys.append(key) if key else absent.append(k))
            elif hist_epoch is not None:
                event_keys.append(f"hist/{epoch(y)}/event/{k}")
                past += 1
        if absent:
            miss("event/{key}", f"{len(absent)} listed event(s) of a live season are not in the index, e.g. "
                 + ", ".join(absent[:10]))
        judged[0] += len(event_keys) - past
        say(f"{past} listed event(s) of past seasons are checked only through the sample")
    for entry in entity_entries:
        if entry.get("for_each") or "{year}" not in entry["path"]:
            continue
        # A team season (team/{team}/{year}): no list names them all, so the sample covers it.
        for season_kind, kind in entry["resolve"].items():
            for y in by_kind[season_kind]:
                if kind == "team_part":
                    keys = sorted(v for part in part_blobs.values() for p, v in part.items()
                                  if TEAM_SEASON.fullmatch(p) and p.endswith(f"/{y}"))
                    season_keys += keys
                    if y in live_index:
                        live_season_keys.update({k: y for k in keys})
                elif kind == "hist" and hist_epoch is not None:
                    season_keys.append(f"hist/{epoch(y)}/team/{SAMPLE_TEAM}/{y}")

    # The sample: entity files read whole, taken in turn from each kind.
    groups = [spread(g, sample) for g in (team_keys, event_keys, season_keys)]
    chosen = []
    while len(chosen) < sample and any(groups):
        for g in groups:
            if g and len(chosen) < sample:
                chosen.append(g.pop(0))
    chosen_urls = [url(k) for k in chosen]
    team_files = set(team_keys)
    agreeing = [0]

    def agrees_with_its_season(k, u, content):
        """A past season's event file against its season figures file: the same `year`, and
        each team event's stored `epa.norm` what the file's table gives."""
        figures = season_figures.get(int(PAST_EVENT.fullmatch(k).group(2)))
        if figures is None:
            return  # the season figures file's own miss is already recorded
        if content.get("year") != figures["year"]:
            miss(u, "its `year` differs from its season figures file's")
            return
        table = figures["norm_epa"]
        wrong = []
        for te in content.get("team_events") or []:
            epa = te.get("epa") or {}
            points = epa.get("total_points")
            if table is not None and not isinstance(points, (int, float)):
                wrong.append(f"team {te.get('team')}'s epa.total_points {points!r} is not a number")
                continue
            want_norm = norm_epa(table, points) if table is not None else None
            if epa.get("norm") != want_norm:
                wrong.append(f"team {te.get('team')}'s epa.norm {epa.get('norm')!r}, the table gives {want_norm!r}")
        if wrong:
            miss(u, f"{len(wrong)} team event(s) differ from its season figures file, e.g. {wrong[0]}")
            return
        agreeing[0] += 1

    def rows_whole(u, content):
        """Each row of `team/{n}` but the current season's keeps every field of its season."""
        for r in content.get("team_years") or []:
            lacking = [key for key in row_keys if key not in r]
            if r.get("year") != curr and lacking:
                miss(u, f"its row of {r.get('year')} lacks {', '.join(lacking)}: a season other than the "
                     "current one keeps every field (make reprocess-curr-year renders every team file)")
                return

    for k, u, (st, _, b) in zip(chosen, chosen_urls, ask(chosen_urls, "GET")):
        if st != 200:
            miss(u, f"{said(st)}, want 200")
            continue
        if k in live_season_keys:
            has_windows(u, b, live_season_keys[k])
        content = decode(b, u)  # a file that does not decode stops the check, naming it
        judged[0] += 1
        if not isinstance(content, dict):
            content = {}  # judged below as a file holding none of its fields
        if PAST_EVENT.fullmatch(k):
            agrees_with_its_season(k, u, content)
        elif k in team_files:
            rows_whole(u, content)
    say(f"{agreeing[0]} sampled event file(s) of past seasons agree with their season figures file")

    # Events of the live seasons: unsettled ones have live copies, a settled one answers 404.
    live_years = [curr] + ([curr - 1] if now_ms < trailing_close_ms(curr - 1) else [])
    unsettled, settled = [], None
    for y in live_years:
        key, why = resolve(f"events/{y}", "manifest" if y in live_index else "hist", y)
        if key is None:
            continue  # its miss is the declared list's, or the index's missing epoch
        st, _, b = get(url(key))
        if st != 200:
            continue
        for e in decode(b, url(key)).get("events", []):
            w = event_window(e.get("start_date"), e.get("end_date"))
            if w is None:
                miss(f"event/{e.get('key')}", f"unreadable dates {e.get('start_date')!r} to "
                     f"{e.get('end_date')!r}; whether it is settled cannot be judged")
                continue
            if w[0] <= now_ms < w[1]:
                unsettled.append(e["key"])
            elif settled is None:
                settled = e["key"]
    want([url(f"live/event/{k}") for k in unsettled])
    say(f"{len(unsettled)} unsettled event(s) in {', '.join(map(str, live_years))}")
    if settled is None:
        say("no settled event in the live seasons: the 404 at a live address is not checked")
    else:
        u = url(f"live/event/{settled}")
        first, _, _ = get(u)
        second, headers, _ = get(u)
        if first != 404 or second != 404:
            miss(u, f"settled event answers {first} then {second}, want 404 twice")
        say(f"settled event {settled}: live address answers {first} then {second}, "
            f"second answer cf-cache-status {headers.get('cf-cache-status', '(none)')}")
    return misses, judged[0]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-url", required=True)
    ap.add_argument("--curr", type=int, required=True)
    ap.add_argument("--first-year", type=int, default=FIRST_YEAR)
    ap.add_argument("--declared", default=str(DECLARED_PATH), help="the declared list of prepared files")
    ap.add_argument("--tries", type=int, default=TRIES, help="tries of a read that times out or answers 429/5xx")
    ap.add_argument("--waits", default=WAITS_S, help="seconds to wait before each next try, comma-separated")
    ap.add_argument("--timeout", type=float, default=TIMEOUT_S, help="seconds a try waits for its answer")
    ap.add_argument("--rate", type=float, default=RATE, help="reads started a second at most (0: no pacing)")
    ap.add_argument("--workers", type=int, default=WORKERS, help="reads at once at most")
    ap.add_argument("--only", action="append", default=None, metavar="PATH",
                    help="check only this declared path (repeatable): the ship's check before anything changes")
    a = ap.parse_args(argv)
    declared_paths = {e["path"] for e in load_declared(a.declared)["files"]}
    unknown = sorted(set(a.only or []) - declared_paths)
    if unknown:
        ap.error(f"--only names a path the declared list does not hold: {', '.join(unknown)}")
    return run(a, http_reads.Reader(tries=a.tries, waits=[float(w) for w in a.waits.split(",") if w],
                                    timeout_s=a.timeout, rate=a.rate))


def run(a, reader, now=lambda: datetime.now(timezone.utc)):
    """The check with its reads through `reader`; prints the reads' summary, then the last line."""
    now_ms = int(now().timestamp() * 1000)
    try:
        misses, judged = check(reader, a.data_url.rstrip("/"), a.curr, now_ms,
                               load_declared(a.declared), first_year=a.first_year, workers=a.workers,
                               only=a.only)
    except http_reads.NoAnswer as e:
        print(reader.summary("check-prepared"))
        sys.exit(f"check-prepared: failed: {e}")
    except Undecodable as e:
        print(reader.summary("check-prepared"))
        sys.exit(f"check-prepared: failed: {e}")
    print(reader.summary("check-prepared"))
    print(last_line(misses, judged))
    sys.exit(1 if misses else 0)


if __name__ == "__main__":
    main()
