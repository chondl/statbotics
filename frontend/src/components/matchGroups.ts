// How match tables group their rows (spec item 12). Import-free, erasable TypeScript.
// The backend owns round, bracket half and heading text (contract 1.2, 1.3); this module
// only sorts matches under them. Files written before the round group by level as today.

import type { APIMatch } from "../types/api";
import type { EventAlliances, PlayoffGroup, Round1Prediction } from "../types/data";

export type MatchGroup = { key: string; title: string; matches: APIMatch[] };

export const COMP_LEVEL_TITLES: { [level: string]: string } = {
  qm: "Qualifications",
  ef: "Eighth Finals",
  qf: "Quarterfinals",
  sf: "Semifinals",
  f: "Finals",
};

export function groupTitle(g: { label: string; note: string | null }): string {
  return g.note ? `${g.label} · ${g.note}` : g.label;
}

// TBA's series order: set, then match.
export function seriesOrder(a: APIMatch, b: APIMatch): number {
  return a.set_number - b.set_number || a.match_number - b.match_number;
}

const LEVEL_ORDER = ["qm", "ef", "qf", "sf", "f"];
const levelRank = (level: string) => {
  const i = LEVEL_ORDER.indexOf(level);
  return i < 0 ? LEVEL_ORDER.length : i;
};

// Today's grouping: one group per level, in play order of the levels.
export function compLevelGroups(matches: APIMatch[]): MatchGroup[] {
  const levels: string[] = [];
  for (const m of matches) if (!levels.includes(m.comp_level)) levels.push(m.comp_level);
  levels.sort((a, b) => levelRank(a) - levelRank(b));
  return levels.map((level) => ({
    key: level,
    title: COMP_LEVEL_TITLES[level] ?? level,
    matches: matches.filter((m) => m.comp_level === level),
  }));
}

const hasRoundFields = (matches: APIMatch[]) =>
  matches.length > 0 && matches.every((m) => m.playoff_round !== undefined && m.playoff_round !== null);

const sameGroup = (m: APIMatch, g: PlayoffGroup) =>
  m.playoff_round === g.round && (m.bracket ?? null) === (g.bracket ?? null);

type Round1Options = {
  round1?: Round1Prediction[] | null;
  alliances?: EventAlliances | null;
  eventKey?: string;
  year?: number;
};

// A Round 1 pairing before the schedule, drawn as an unplayed match with no key and no time.
function pairingMatch(p: Round1Prediction, g: PlayoffGroup, opts: Round1Options): APIMatch | null {
  const red = opts.alliances?.list?.find((a) => a.number === p.red);
  const blue = opts.alliances?.list?.find((a) => a.number === p.blue);
  if (!red || !blue) return null;
  const finals = g.round === "finals";
  const side = (teams: number[]) => ({
    team_keys: teams.slice(0, 3),
    surrogate_team_keys: [] as number[],
    dq_team_keys: [] as number[],
  });
  return {
    key: "",
    year: opts.year ?? 0,
    event: opts.eventKey ?? "",
    week: 0,
    elim: true,
    comp_level: finals ? "f" : "sf",
    set_number: finals ? 1 : p.set_number,
    match_number: finals ? p.set_number : 1,
    match_name: "",
    display_name: finals ? `Finals ${p.set_number}` : `Playoff Match ${p.set_number}`,
    playoff_round: g.round,
    bracket: g.bracket,
    red_alliance: red.chip,
    blue_alliance: blue.chip,
    time: 0,
    predicted_time: null,
    status: "Upcoming",
    alliances: { red: side(red.teams), blue: side(blue.teams) },
    pred: {
      winner: p.red_win_prob >= 0.5 ? "red" : "blue",
      red_win_prob: p.red_win_prob,
      red_score: p.red_score,
      blue_score: p.blue_score,
    },
    result: {} as APIMatch["result"],
  };
}

// The Playoff Matches tab: one group per round heading that has matches, in play order;
// Round 1 also shows the published pairings whose matches are not scheduled yet.
export function playoffMatchGroups(
  matches: APIMatch[],
  groups: PlayoffGroup[] | null | undefined,
  opts: Round1Options = {}
): MatchGroup[] {
  const playoffs = matches.filter((m) => m.elim);
  if (!groups || groups.length === 0 || (playoffs.length > 0 && !hasRoundFields(playoffs))) {
    return compLevelGroups(playoffs);
  }
  const target = groups.find((g) => g.round === "r1") ?? groups[0];
  const out: MatchGroup[] = [];
  for (const g of groups) {
    const rows = playoffs.filter((m) => sameGroup(m, g));
    if (g === target && opts.round1) {
      const scheduled = new Set(rows.map((m) => (g.round === "finals" ? m.match_number : m.set_number)));
      for (const p of opts.round1) {
        if (scheduled.has(p.set_number)) continue;
        const m = pairingMatch(p, g, opts);
        if (m) rows.push(m);
      }
    }
    rows.sort(seriesOrder);
    if (rows.length > 0) out.push({ key: `${g.round}-${g.bracket ?? ""}`, title: groupTitle(g), matches: rows });
  }
  const placed = new Set(out.flatMap((g) => g.matches));
  const rest = playoffs.filter((m) => !placed.has(m));
  return out.concat(compLevelGroups(rest));
}

// A team page's event block: qualifications, then the playoffs under the team's alliance
// ("Playoffs · Alliance 1"). Files written before the round group by level as today.
export function teamMatchGroups(matches: APIMatch[], allianceName: string | null): MatchGroup[] {
  const quals = matches.filter((m) => !m.elim);
  const playoffs = matches.filter((m) => m.elim);
  if (playoffs.length > 0 && !playoffs.every((m) => m.display_name)) {
    return compLevelGroups(matches);
  }
  const out: MatchGroup[] = [];
  if (quals.length > 0) out.push({ key: "qm", title: COMP_LEVEL_TITLES.qm, matches: quals });
  if (playoffs.length > 0) {
    out.push({
      key: "playoffs",
      title: allianceName ? `Playoffs · ${allianceName}` : "Playoffs",
      matches: playoffs,
    });
  }
  return out;
}

// The match page's round line: the heading's label ("Round 1 · Upper bracket"), or null.
export function roundLabel(
  m: { elim: boolean; playoff_round?: string | null; bracket?: string | null },
  groups: PlayoffGroup[] | null | undefined
): string | null {
  if (!m.elim || !m.playoff_round || !groups) return null;
  const g = groups.find((x) => x.round === m.playoff_round && (x.bracket ?? null) === (m.bracket ?? null));
  return g ? g.label : null;
}

// The matches before and after `key` in an ordered list.
export function neighbors<T extends { key: string }>(order: T[], key: string): { prev: T | null; next: T | null } {
  const i = order.findIndex((m) => m.key === key);
  if (i < 0) return { prev: null, next: null };
  return { prev: order[i - 1] ?? null, next: order[i + 1] ?? null };
}

// The match page's arrows: qualification matches by number, then the playoffs in the
// Playoff Matches tab's order. Before the round, qualification matches only, as today.
export function playOrder(matches: APIMatch[], groups: PlayoffGroup[] | null | undefined): APIMatch[] {
  const quals = matches.filter((m) => !m.elim).sort((a, b) => a.match_number - b.match_number);
  const playoffs = matches.filter((m) => m.elim);
  if (!groups || groups.length === 0 || !hasRoundFields(playoffs)) return quals;
  return quals.concat(playoffMatchGroups(playoffs, groups).flatMap((g) => g.matches));
}
