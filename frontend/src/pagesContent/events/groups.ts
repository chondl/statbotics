// The Events page's event groups (item 11). Import-free, erasable TypeScript, tested
// by tests/eventsGroups.test.mjs. The being-played rule comes in as an argument
// (FE-1's src/dates/beingPlayed.ts, contract 5.3).

export type GroupedEvent = {
  key: string;
  start_date: string;
  end_date: string;
  timezone?: string | null;
  current_match?: number;
  epa?: { mean?: number | null } | null;
};

export type BeingPlayedRule = {
  isBeingPlayed: (
    e: { start_date: string; end_date: string; timezone?: string | null },
    now: Date
  ) => boolean;
  localDate: (now: Date, timeZone: string) => string;
};

export type GroupName = "Ongoing" | "Upcoming" | "Completed";

export const GROUP_NAMES: GroupName[] = ["Ongoing", "Upcoming", "Completed"];

// Each group shows this many events until "Show all N" is pressed.
export const GROUP_CUTOFF = 50;

function strength(e: GroupedEvent): number {
  return e?.epa?.mean ?? 0;
}

// The event's own date at `now`: in its time zone, or the UTC date without one.
function eventToday(e: GroupedEvent, now: Date, rule: BeingPlayedRule): string {
  if (e.timezone) {
    try {
      return rule.localDate(now, e.timezone);
    } catch (err) {
      // fall through to UTC
    }
  }
  return now.toISOString().slice(0, 10);
}

// Ongoing: being played (its dates include today in its own time zone); events
// playing matches first, then the strongest field. Upcoming: starts after its own
// today; soonest first. Completed: the rest; most recent first.
export function groupEvents<T extends GroupedEvent>(
  events: T[],
  now: Date,
  rule: BeingPlayedRule
): { [name in GroupName]: T[] } {
  const ongoing: T[] = [];
  const upcoming: T[] = [];
  const completed: T[] = [];
  for (const e of events) {
    if (rule.isBeingPlayed(e, now)) ongoing.push(e);
    else if (e.start_date > eventToday(e, now, rule)) upcoming.push(e);
    else completed.push(e);
  }
  ongoing.sort((a, b) => {
    const aPlaying = (a.current_match ?? 0) > 0;
    const bPlaying = (b.current_match ?? 0) > 0;
    if (aPlaying !== bPlaying) return aPlaying ? -1 : 1;
    return strength(b) - strength(a);
  });
  upcoming.sort((a, b) =>
    a.start_date === b.start_date ? strength(b) - strength(a) : a.start_date < b.start_date ? -1 : 1
  );
  completed.sort((a, b) => {
    if (a.end_date !== b.end_date) return a.end_date > b.end_date ? -1 : 1;
    if (a.start_date !== b.start_date) return a.start_date > b.start_date ? -1 : 1;
    return strength(b) - strength(a);
  });
  return { Ongoing: ongoing, Upcoming: upcoming, Completed: completed };
}

// The events a group shows: all when expanded or when it has no more than the cutoff.
export function shownEvents<T>(events: T[], expanded: boolean): T[] {
  return expanded ? events : events.slice(0, GROUP_CUTOFF);
}

// Whether a group has the Show all / Show first 50 buttons.
export function hasShowAll(count: number): boolean {
  return count > GROUP_CUTOFF;
}

export function showAllLabel(count: number, expanded: boolean): string {
  return expanded ? `Show first ${GROUP_CUTOFF}` : `Show all ${count}`;
}

// The line beside the second button, when the group is cut.
export function showingLine(count: number, name: GroupName): string {
  return `Showing ${GROUP_CUTOFF} of ${count} ${name.toLowerCase()} events`;
}

// The jump list: one entry per non-empty group, shown only when two or more are.
export function jumpList(counts: { [name in GroupName]: number }): {
  name: GroupName;
  count: number;
}[] {
  const items = GROUP_NAMES.filter((name) => counts[name] > 0).map((name) => ({
    name,
    count: counts[name],
  }));
  return items.length >= 2 ? items : [];
}

// An event's status line: the backend's `display_status_str` when the file has it;
// otherwise the older `status_str` in Playoff wording ("Elims Ongoing" → "Playoffs Ongoing").
export function eventStatusText(e: {
  display_status_str?: string | null;
  status_str?: string | null;
}): string {
  if (e.display_status_str) return e.display_status_str;
  return (e.status_str || "").replace(/\bElims\b/g, "Playoffs").replace(/\bElim\b/g, "Playoff");
}
