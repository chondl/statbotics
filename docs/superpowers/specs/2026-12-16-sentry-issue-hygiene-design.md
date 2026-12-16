# Sentry issue hygiene: design

The mirror's two Sentry projects, `statbotics-server` and `statbotics-pages`, keep an
issue list that answers one question: is anything wrong now? **An unresolved issue means
something is wrong now and someone should act.** When the mirror is healthy the list is
empty. Everything here stays inside Sentry's free Developer plan (5,000 errors and 5 GB of
log lines a month) and uses no paid feature.

## One cause, one issue

Every report follows the report rule ([DEPLOY.md, "What a report says"](../rig/deploy/DEPLOY.md#what-a-report-says)):
a report with an error is grouped by Sentry by its stack trace and type; a report with
none carries a fingerprint that names the fault.

- **A status line** is grouped by the kind of file and the answer:
  `["status-line", <kind>, <status>]`, where the kind is the path's first segment and "/…"
  (`event/…`, `team/…`, `teams/…`), or the whole path when it has no "/". Its title names the
  same kind (`Page could not load its data: event/… answered 404`), because an issue keeps the
  title of its latest event. The tag `subject` names the file, so Sentry's tag summary lists
  the files. A client holding an old index fails on many event files at once: one issue, not
  one per event. The page collector's daily limit (one report per distinct report per
  browser per UTC day) still counts each file apart.
- **A deploy failure** is one issue per step of `make ship` (`["ship step failed: <step>"]`),
  whatever the release; a pipeline failure, one per source, kind and subject; an alert of the
  failure check, one per source and reason.

## Notes from pages

Two things a page sees are leading indicators, not failures: a read that worked only
through the index read again at a fresh address (`stale-index-recovered`: the visitor saw
the data, but something served an index older than its files) and a page read past a
browser store that did not answer within `STORE_SILENT_MS` (`store-silent`: a visitor's
browser, not the mirror). Neither is something wrong now that someone should act on at
once, so neither is an issue: the page collector sends each as a log line of the pages
project at level `warn`, the pattern of the server's leading-indicator notes (`run-slow`,
`store-retrying` and the others, which are log lines too). A note sends no mail and does
not stand in `make sentry-open`; it is counted and read in the log lines (`make
sentry-recent-logs`, whose rows carry the project and message; the attributes `kind`,
`subject`, `page` and `first_step` say the rest). The collector's limits hold for notes as
for issues (one of each note a browser a UTC day, five reports a page load), so a count is
of browsers a day. Whoever checks the mirror reads them with the server's notes; a count
that grows from day to day is the cause to find, as for a note that stands on the server.
A read that fails after a silent store is still a status line, an issue.

## Test reports

`make sentry-test` and the server's `--test` entry send their error with the environment
`test`. A test report's issue (tag `kind` `test`) is archived for good (Sentry's state
"archived forever"): a later test adds an event to it, opens nothing and mails nothing.
`make sentry-setup`, `make sentry-test` (after reading its log lines back) and `make
sentry-open` each archive any test report left unresolved. Only an issue whose fingerprint
no real report sends is archived for good: the test reports' own (`["server test error"]`,
`["rig test error"]`). An issue a test made with the fingerprint of a real failure (a
deliberately failed workflow run, a step failed by hand) is resolved with a comment instead,
so a real failure reopens it and mails; archived for good, it would join the archived issue
silently.

## Deploy failures

Each step of `make ship` runs inside `sentry_report.py run`. A step that fails sends
`Deploy failed at <step> (release <12 hex>)`; a step that passes resolves its own open issue
and prints `sentry: resolved <issue>: <step> passed`. So a false alarm of a check clears at
the next ship whose check passes, and a later failure of the step reopens the issue as a
regression. The passing step reads Sentry's interface with `SENTRY_AUTH_TOKEN`; when the
token is absent or Sentry cannot be asked it prints why and changes no exit code (F13.4:
Sentry being down never stops a ship), and the issue stays open in `make sentry-open`.

## Alerts of the failure check

An alert of the failure check (`Job late`, `Cycle late`, `Run not finished`, `Failure check
failing`, `Failure record unreadable`; tag `reason`) reports a state. `make sentry-open`
resolves such an issue once the failure check names its source neither failing nor
standing: the state has cleared, and a new alert reopens it. Without a verdict from the
failure check `make sentry-open` stops and changes nothing.

Every other server issue reports a defect, which a person resolves once it is fixed. Sentry's
auto-resolve by age (the project setting `resolveAge`) stays off on both projects: a failure
that stands sends one error and then only log lines, so an age rule would resolve a failure
that still stands.

## Reports from outside the mirror

- **Crawlers.** A report carries no request header, so Sentry's crawler filter cannot see a
  crawler's user agent. The page collector does not start in a browser whose user agent
  names itself a bot, crawler, spider or slurp (bingbot, Googlebot, YandexBot): what a
  crawler's renderer meets, such as an index days old, is no visitor's. The user agent is
  read in the page and never sent.
- **Browser extensions and other origins.** Sentry's browser-extension filter stays on in
  the pages project. An uncaught Error kept from an `error` event carries the event's
  `file`, `line` and `column`, so an error with no stack of its own names the script that
  threw it.
- **Legacy browsers.** Sentry's legacy-browser filter stays on; it acts only where Sentry
  knows the browser.

Sentry's missing-chunk filter (`chunk-load-error`) and hydration filter
(`react-hydration-errors`) stay off in the pages project; `make
sentry-setup` sets them off and reports either found on (Sentry starts both on in a new
project). Neither comes from outside the mirror. A script file a page cannot load is one the
deploy should still serve: each ship carries every retained build's files for 7 days after
the build stopped being the newest ([DEPLOY.md, "The carry period"](../rig/deploy/DEPLOY.md#10-static-site)),
and the ship check asks each of them. A hydration error means the page as exported and the
page as first drawn in the browser disagree, a fault of that page; the page suite fails on
one at every address it loads. So each is a real fault, reported as an issue: a part of a page
whose code did not load, or a simulation worker that did not start, shows its status line
and sends a caught error; a hydration error arrives as React throws it. How Sentry groups a
`ChunkLoadError` across chunks and builds is not yet seen.

A report from outside the mirror that still arrives is resolved with a comment saying
whose it is.

## The check: `make sentry-open`

`make sentry-open` lists every unresolved issue of the mirror's two projects, and of no other
project of the organisation: its id, project, event
count, first seen with its age, last seen and the release of its latest event, then its
title; its last line is `sentry-open: nothing open` or the count. Sentry's search answers at
most 100 issues; a full page ends the list with a line saying more may be unresolved than
are listed, and the check fails. Before listing it archives
test reports and resolves cleared alerts, printing each. The root
[CLAUDE.md](../../../CLAUDE.md), "Checking that the mirror runs well", makes it a step of
every check: each issue is fixed, or resolved in Sentry with a comment saying why (resolved
in the release that fixed it where one did, so a regression reopens it), and any issue left
open has an owner named.

## Mail

The one alert workflow (`statbotics: mail on a new issue or a monitor`, made by
`make sentry-setup`) mails the organisation's one member on a new issue, a regression and
an archived issue that reappears, in either project, and on either monitor. Grouping status
lines by kind of file makes fewer new issues and so less mail. Resolving a deploy failure or
a cleared alert means its next occurrence mails once, as a regression: one mail per episode
of something wrong, none while it stands.

## What changes elsewhere

- `frontend/src/api/errorReports.ts`: status-line fingerprint and title by kind of file;
  the collector does not start for a crawler; an Error from an `error` event carries its
  file, line and column; the notes `store-silent` and `stale-index-recovered` are log lines,
  not issues. The report table of [frontend/CLAUDE.md](../../../frontend/CLAUDE.md) and
  [DEPLOY.md's report rule](../rig/deploy/DEPLOY.md#what-a-report-says) follow.
- `docs/superpowers/rig/deploy/sentry_report.py`: a passing step resolves its issue; the rig's
  test report has the environment `test`.
- `backend/src/failures/sentry.py`: the server's test report has the environment `test`.
- `docs/superpowers/rig/deploy/sentry_setup.py`: `open` and `archive-tests`; `setup`
  archives test reports and sets the pages project's `chunk-load-error` and
  `react-hydration-errors` filters off. The Makefile gains `make sentry-open`; `make sentry-test` archives
  its reports.
- `make sentry-recent` stays, for what arrived in a period; `make sentry-open` replaces it
  in the check.
