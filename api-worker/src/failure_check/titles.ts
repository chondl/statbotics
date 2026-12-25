// The Sentry title of an item the failure check finds newly failing, ported from
// backend/src/failures/__init__.py (`TITLES`, `title`, `check_title`; the report rule,
// DEPLOY.md "What a report says") and held to the titles the Python gives in the vectors.
// The items only the judging by the switch record makes (interface 3) have titles of their own.
import { SOURCES } from "./sources";
import { CALENDAR_KEY, PAUSE_KEY, recordKey, STARTED_KEY, WRITER_STATE_KEY } from "./stored";
import type { Item } from "./verdict";

// Per kind: the head, the rest with a subject ({} is the subject in words) and without one.
const TITLES: Record<string, [string, string, string]> = {
  "read-failed": ["Update stopped", "could not read {}", "could not read a file"],
  "write-failed": ["Update stopped", "could not write {}", "could not write a file"],
  "render-failed": ["File not rebuilt", "could not build {}", "could not build a file"],
  "snapshot-unreadable": ["Snapshot unreadable", "could not read the snapshot of {}", "could not read a snapshot"],
  "live-copy-behind": [
    "Live copies behind",
    "they have differed from the index for over 15 minutes",
    "they have differed from the index for over 15 minutes",
  ],
  "health-check-failed": ["Health check failed", "{}", "a check failed"],
  "tba-rejected": ["TBA refused the mirror's key", "reading {}", "reading TBA"],
  "tba-unreadable": ["TBA answer not readable", "{}", "an answer"],
  "tba-gone": ["TBA no longer has it", "404 for {}; the stored answer stays", "404 for a path the mirror holds; the stored answer stays"],
  "run-failed": ["Update stopped", "an error no code caught, {}", "an error no code caught"],
  "row-store-failed": ["Row store not updated", "{} refused or not answered", "a send refused or not answered"],
  "row-store-differs": ["Row store differs", "{} is not as the tables hold it", "a table is not as the tables hold it"],
  "row-store-owed": ["Row store behind for over {bound}", "{} has rows the row store has not had", "rows the row store has not had"],
  "watcher-behind": [
    "Watcher behind",
    "{} not written within its time after it appeared at TBA",
    "a change not written within its time after it appeared at TBA",
  ],
  "watcher-differs": [
    "Watcher differs",
    "{} is not what the whole season computes from the same answers",
    "a row or file is not what the whole season computes from the same answers",
  ],
  "watcher-blind": ["Watcher blind", "every question about {} went unanswered", "every question about an event went unanswered"],
  "watcher-lease-lost": ["Watcher lost its write right", "another writer wrote {} first", "another writer wrote first"],
  "purge-failed": ["Purge failed", "Cloudflare did not take the purge of {}", "Cloudflare did not take a purge"],
};

// run_lines.OWED_BOUNDS, by the subject.
function owedBound(subject: string | null): string {
  return subject !== null && subject.endsWith("/changed") ? "15 min" : "26 h";
}

function inWords(subject: string): string {
  if (/^\d{4}$/.test(subject)) return `season ${subject}`;
  if (/^\d{4}[a-z0-9]+$/.test(subject)) return `event ${subject}`;
  return subject;
}

/** A failure's title, e.g. `Update stopped: could not write manifest.json (cycle-current)`. */
export function title(source: string, kind: string, subject: string | null): string {
  const known = TITLES[kind];
  // Every failure kind has its title (KINDS_FAILURE and TITLES as built); one without is an
  // error, as it is in the Python.
  if (known === undefined) throw new Error(`no title for the failure kind ${kind}`);
  const [head, withSubject, without] = known;
  const what = subject === null ? without : withSubject.replace("{}", inWords(subject));
  return `${head.replace("{bound}", owedBound(subject))}: ${what} (${source})`;
}

function duration(minutes: number): string {
  return minutes % 60 === 0 ? `${minutes / 60} h` : `${minutes} min`;
}

const OTHER_KEYS: Record<string, string> = {
  _started: STARTED_KEY,
  pause: PAUSE_KEY,
  calendar: CALENDAR_KEY,
  writer_state: WRITER_STATE_KEY,
};

export function checkTitle(item: Item): string {
  const src = SOURCES.get(item.source);
  if (item.reason === "no-start") return `Source not judged: ${item.source} has no judging start in ${STARTED_KEY}`;
  if (item.reason === "late" && src !== undefined) {
    const late = src.late;
    if (late.rule === "switch-bound") return `Writer switch late: the switch record's step has passed its bound (${item.source})`;
    if (late.rule === "calendar-age") return `Starter late: the grant has written no calendar for ${late.seconds} s`;
    if (late.rule === "watch-day") return `Watcher late: ${item.source} has finished no cycle for ${late.seconds} s on a watch day`;
    if (late.rule === "change-seen") {
      return `Cycle late: ${item.source} has not finished ${duration(late.minutes as number)} after a change at TBA was seen`;
    }
    return `Job late: ${item.source} has not finished for ${duration(late.minutes as number)}`;
  }
  if (item.reason === "not-finished" && src !== undefined) {
    return `Run not finished: ${item.source} started and has not finished within ${duration(src.late.minutes as number)}`;
  }
  if (item.reason === "failed" && item.kind !== null) return `Failure check failing: ${title(item.source, item.kind, item.subject)}`;
  return `Failure record unreadable: ${OTHER_KEYS[item.source] ?? recordKey(item.source)}`;
}
