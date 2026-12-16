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
- **A deploy failure** is one issue per step of `make ship` (`["ship step failed", <step>]`),
  whatever the release; a pipeline failure, one per source, kind and subject; an alert of the
  failure check, one per source and reason.

## Test reports

`make sentry-test` and the server's `--test` entry send their error with the environment
`test`. A test report's issue (tag `kind` `test`) is archived for good: a later test adds an
event to it, opens nothing and mails nothing. `make sentry-setup`, `make sentry-test` (after
reading its log lines back) and `make sentry-open` each archive any test report left
unresolved.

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

A report from outside the mirror that still arrives is resolved with a comment saying
whose it is.

## The check: `make sentry-open`

`make sentry-open` lists every unresolved issue of both projects: its id, project, event
count, first seen with its age, last seen and the release of its latest event, then its
title; its last line is `sentry-open: nothing open` or the count. Before listing it archives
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
  file, line and column. `frontend/CLAUDE.md`'s report table and DEPLOY.md's report rule
  follow.
- `docs/superpowers/rig/deploy/sentry_report.py`: a passing step resolves its issue; the rig's
  test report has the environment `test`.
- `backend/src/failures/sentry.py`: the server's test report has the environment `test`.
- `docs/superpowers/rig/deploy/sentry_setup.py`: `open` and `archive-tests`; `setup`
  archives test reports. The Makefile gains `make sentry-open`; `make sentry-test` archives
  its reports.
- `make sentry-recent` stays, for what arrived in a period; `make sentry-open` replaces it
  in the check.
