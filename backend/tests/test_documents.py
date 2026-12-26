"""The documents say what the code does (requirements G4, G5, F9.1, F13.6).

The firm rule, the review lens and the brief line are in the root CLAUDE.md's
"Fallbacks" section word for word, with the fallback guards' scope; the
tenet carries its exception for error reports and the robot photo word for
word; and no document promises a fallback the code lacks.
"""

import re
from pathlib import Path

from tests.test_allowed_fallbacks import SCOPE as PYTHON_SCOPE

REPO = Path(__file__).resolve().parents[2]
ROOT_CLAUDE = REPO / "CLAUDE.md"
FRONTEND_GUARD = REPO / "frontend" / "tests" / "fallbacks.test.mjs"

# Historical records (specs, plans, research) quote the old text on purpose.
RECORDS = ("docs/superpowers/specs/", "docs/superpowers/plans/", "docs/superpowers/research/")

FIRM_RULE = (
    "**When something expected is absent, find out why and fix the writer.** Do not make "
    "the reader cope: no catch that carries on, no default for data that should be there, no "
    "second address. A degradation, keeping on in a reduced way when something is missing, "
    "is the owner's decision, written in the design document. When a fix seems to need one, "
    "stop, and ask the owner with the facts; do not ship it meanwhile. Every degradation the "
    "code keeps is on the allowed-fallbacks list "
    "(`backend/tests/data/allowed_fallbacks.json`), whose size a test pins."
)
LENS = (
    "Does each change fix a cause or hide a symptom? For every new or changed catch, "
    "default, retry, skip or second address, name what is absent or failing, why, and where "
    "the failure stays visible: the status line, a failing check, the failure record or "
    "Sentry. A change that makes a symptom disappear without fixing why it happened is a "
    "finding."
)
BRIEF_LINE = (
    "When something expected is missing or failing, find out why and fix it where it is "
    "written; never add a fallback, default, catch or second address to make the symptom go "
    "away; a degradation is the owner's decision, not yours."
)
TENET_EXCEPTION = (
    "**A page may send error reports to Sentry, may fetch a team's robot photo from The "
    "Blue Alliance and the image host it names, the match page may show the match's video "
    "in YouTube's embedded player, the event page's Simulation and SOS tabs may read match "
    "schedule templates from Cheesy Arena on GitHub, and every page runs Cloudflare's Web "
    "Analytics beacon. It sends nothing else to any outside service.** The page collector (`frontend/src/api/errorReports.ts`) is the only code that "
    "sends error reports; it reads no data from Sentry, and before the page's content is drawn "
    "it does nothing but keep an error for later. The robot photo helper "
    "(`frontend/src/utils.tsx`) is the only code that reads from The Blue Alliance. The match "
    "page's video (`frontend/src/pagesContent/match/[match_id]/video.tsx`) is the only code "
    "that loads YouTube's player, which loads its own scripts and the video from YouTube and "
    "Google. The event page's worker (`frontend/src/pagesContent/event/[event_id]/worker.ts`) "
    "is the only code that reads the schedule templates, from "
    "`raw.githubusercontent.com/Team254/cheesy-arena`; they are not in the store of prepared "
    "files because Cheesy Arena's licence does not clearly allow redistributing them. A "
    "frontend test (`frontend/tests/guards.test.mjs`) keeps each the only one. Cloudflare "
    "writes the Web Analytics beacon into every page it serves to a browser (a setting of the "
    "site's zone at Cloudflare; the export holds no such tag and no code of the site names it): "
    "a module script from `static.cloudflareinsights.com`, which reports the page's load to "
    "the site's own address `/cdn-cgi/rum`, answered by Cloudflare."
)
SETTINGS_FILES = ("backend/src/settings.py", "frontend/next.config.js")


def _flat(markdown: str) -> str:
    """Prose as one line: block-quote marks dropped, whitespace collapsed."""
    lines = [re.sub(r"^\s*>\s?", "", line) for line in markdown.splitlines()]
    return " ".join(" ".join(lines).split())


def _section(markdown: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", markdown, re.M | re.S)
    assert m, f"no section '## {title}'"
    return m.group(1)


def _frontend_globs() -> set[str]:
    block = re.search(r"export const SCOPE = \{(.*?)\};", FRONTEND_GUARD.read_text(), re.S)
    assert block, "the frontend guard's SCOPE"
    return set(re.findall(r'"([^"]+)"', block.group(1)))


def _documents() -> list[Path]:
    docs = []
    for path in REPO.rglob("*.md"):
        rel = path.relative_to(REPO).as_posix()
        if "node_modules" in path.parts or rel.startswith(RECORDS) or rel.startswith(".worktrees/"):
            continue
        docs.append(path)
    return docs


def test_the_firm_rule_the_lens_and_the_guards_scope_are_in_their_files():
    root = ROOT_CLAUDE.read_text()
    fallbacks = _section(root, "Fallbacks")
    flat = _flat(fallbacks)
    for text in (FIRM_RULE, LENS, BRIEF_LINE):
        assert text in flat, text[:60]
    assert TENET_EXCEPTION in _flat(_section(root, "Tenet: pages read only static files"))
    # The guards' scope: every glob both guards scan, and nothing else, as a code span.
    globs = set(PYTHON_SCOPE) | _frontend_globs()
    spans = set(re.findall(r"`([^`]+)`", fallbacks))
    assert globs <= spans, sorted(globs - spans)
    listed = {
        s for s in spans if "*" in s and s.split("/")[0] in ("backend", "docs", "frontend", "api-worker")
    }
    assert listed <= globs, sorted(listed - globs)
    for name in SETTINGS_FILES + ("backend/tests/test_allowed_fallbacks.py", "frontend/tests/fallbacks.test.mjs"):
        assert f"`{name}`" in fallbacks, name


FALLBACK_TO_SITE_API = re.compile(
    r"(fall(s|ing)?[ -]?back|fallback)\W+(\w+\W+){0,3}(the )?site API|API-served", re.I
)


def test_no_document_promises_a_fallback_to_the_site_api():
    found = []
    for doc in _documents():
        for m in FALLBACK_TO_SITE_API.finditer(_flat(doc.read_text())):
            found.append(f"{doc.relative_to(REPO)}: {m.group(0)}")
    assert found == []


def test_the_fallback_pattern_finds_the_wordings_it_must():
    for text in (
        "Years missing from the new epoch fall\nback to the site API, which serves",
        "The frontend reads from these buckets first, falling back to the site API.",
        "a fallback to the site API",
        "an unchanged year stays API-served",
    ):
        assert FALLBACK_TO_SITE_API.search(_flat(text)), text


MAKEFILE = REPO / "docs" / "superpowers" / "rig" / "deploy" / "Makefile"
MAKE_DOCUMENTS = (
    "docs/superpowers/rig/deploy/DEPLOY.md",
    "docs/superpowers/rig/DATA-REFRESH.md",
    "backend/CLAUDE.md",
)
# Targets the seeing ship and the failing ship removed; a document naming one
# sends a reader to a command that no longer exists. (`make site-route`, whose
# name is a prefix of the kept `site-route-show`, is caught by the check of
# every `make <target>` against the Makefile.)
REMOVED_TARGETS = ("mirror-env", "mirror-copy", "job-mirror-check", "site-route-back", "build-web", "deploy-web")
MAKE_COMMAND = re.compile(r"(?:`|^|\$ |&& |\b[A-Z][A-Z0-9_]*=\S* )make ([a-z][a-z0-9-]*)")


def _make_targets() -> set[str]:
    # The Makefile and the match-day rehearsal's targets it includes (matchday.mk).
    text = MAKEFILE.read_text() + (MAKEFILE.parent / "matchday.mk").read_text()
    return set(re.findall(r"^([a-zA-Z][a-zA-Z0-9_-]*):", text, re.M))


def test_no_document_names_a_removed_make_target():
    known = _make_targets()
    found = []
    for rel in MAKE_DOCUMENTS:
        text = _flat((REPO / rel).read_text())
        found += [f"{rel}: {name}" for name in REMOVED_TARGETS if re.search(rf"\b{name}\b", text)]
        found += [f"{rel}: make {name}" for name in sorted(set(MAKE_COMMAND.findall(text)) - known)]
    assert found == []


def test_the_make_command_pattern_finds_the_wordings_it_must():
    for text, name in (
        ("run `make mirror-copy` first", "mirror-copy"),
        ("$ make ship-check", "ship-check"),
        ("make reprocess-year YEAR=2025", "reprocess-year"),
        ("cd x && make info", "info"),
        ("`MIN=30 make pipeline-errors` lists", "pipeline-errors"),
    ):
        assert MAKE_COMMAND.findall(text) == [name], text


# The documents the way-back table names (requirements F3.1; details, "The way
# back: what goes and what stays"). The bare words "way back" are not in the pattern: since
# the watcher-in-production design they name its return of production to the tick, a thing
# the operating documents describe; the old frontend's way back is found by its own wordings.
OPERATING_DOCUMENTS = (
    "CLAUDE.md",
    "backend/CLAUDE.md",
    "frontend/CLAUDE.md",
    "docs/superpowers/rig/deploy/DEPLOY.md",
    "docs/superpowers/rig/DATA-REFRESH.md",
    "docs/superpowers/rig/STAGING.md",
    "docs/superpowers/rig/BILLING.md",
    "docs/superpowers/rig/RIG.md",
)
WAY_BACK = re.compile(
    r"site-route-back|keeps its last image|read-triggered|"
    r"frontend deployed before|keeps its layout|readable by the old frontend|"
    r"schema-1 `blobs` map|ping route stays|`yarn start`|next start",
    re.I,
)
DECOMMISSIONING = "11. The decommissioning"


def _way_back_named(rel: str, text: str) -> list[str]:
    found = [f"{rel}: {m.group(0)}" for m in WAY_BACK.finditer(_flat(text))]
    # The old frontend's service is named only where the decommissioning deletes it.
    outside = re.sub(rf"^## {re.escape(DECOMMISSIONING)}.*?(?=^## |\Z)", "", text, flags=re.M | re.S)
    if "statbotics-web-pp" in outside:
        found.append(f"{rel}: statbotics-web-pp outside '## {DECOMMISSIONING}'")
    return found


def test_no_document_describes_the_way_back_or_keeps_google_s_layout_for_it():
    found = []
    for rel in OPERATING_DOCUMENTS:
        found += _way_back_named(rel, (REPO / rel).read_text())
    assert found == []


def test_the_way_back_pattern_finds_the_wordings_it_must():
    for text in (
        "keeps its last image, unused, as the way back (`make site-route-back`)",
        "the read-triggered ping is legacy",
        "keeps its layout (`manifest.json` schema 1): the frontend deployed before the round reads it",
        "`yarn start` and the `Dockerfile`",
        "Cloud Run service `statbotics-web-pp` (the site's server)",
    ):
        assert _way_back_named("x.md", text), text
    kept = "## 11. The decommissioning\n\nThe Cloud Run service `statbotics-web-pp` goes.\n"
    assert _way_back_named("x.md", kept) == []
    # The watcher-in-production design's way back (production returned to the tick) is
    # described, by that name.
    assert _way_back_named("x.md", "**The way back** (`DATA_WRITER=tick` merged and shipped)") == []


def test_the_root_claude_md_says_how_to_check_that_the_mirror_runs_well():
    # The leading-indicator notes send no mail (the owner's decision): this paragraph is how
    # they are heard, so it keeps naming every note and every command they are read with.
    from src import failures
    from src.failures import run_lines

    operating = _section(ROOT_CLAUDE.read_text(), "Deploying & operating the staging mirror")
    m = re.search(r"^### Checking that the mirror runs well\s*$(.*?)(?=^#|\Z)", operating, re.M | re.S)
    assert m, "no paragraph 'Checking that the mirror runs well' under 'Deploying & operating'"
    paragraph = _flat(m.group(1))
    for note in run_lines.TRENDS + failures.API_TRENDS + ("health-check-noted",):
        assert note in failures.KINDS_NOTE, note
        assert f"`{note}`" in paragraph, note
    import inspect

    from src.data import invariants_event
    from src.data.invariants_event import INVARIANTS

    assert "match_order" in [check.__name__ for check in INVARIANTS]
    assert "health-check-failed" in failures.KINDS_FAILURE
    # The log line the paragraph names is the one the check prints.
    assert 'print(f"MATCH ORDER {event_key} times_not_kept={n}")' in inspect.getsource(
        invariants_event.match_order
    )
    for named in ("`health-check-failed`", "`match_order`", "`MATCH ORDER <event> times_not_kept=<n>`"):
        assert named in paragraph, named
    # The pages' three notes are log lines, no issue (the issue hygiene design, "Notes from
    # pages"), so they are heard only here too.
    collector = (ROOT_CLAUDE.parent / "frontend" / "src" / "api" / "errorReports.ts").read_text()
    assert "sentry.logger.warn(" in collector
    for note in ("store-silent", "stale-index-recovered", "season-figures-mismatch"):
        assert f'kind: "{note}"' in collector, note
        assert f"`{note}`" in paragraph, note
    for command in ("make failure-check", "make info", "make sentry-open", "make runs",
                    "make sentry-recent-logs", "make api-latency"):
        assert f"`{command}" in paragraph, command
    # The issue hygiene design: whoever checks leaves Sentry's issue list empty when the
    # mirror is healthy, each issue fixed or resolved with a reason.
    assert "resolve" in paragraph and "empty" in paragraph


def test_tba_key_appears_in_no_document():
    named = [str(d.relative_to(REPO)) for d in _documents() if re.search(r"\bTBA_KEY\b", d.read_text())]
    assert named == []
