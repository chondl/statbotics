// The official Ranking Score (choice 4). Import-free, erasable TypeScript.
//
// The team event's `rps` and qualification `count` leave out matches in which the team was
// disqualified. FIRST counts such a match as played with no RPs, so its Ranking Score
// divides the same RPs by more matches: 1323 at the 2026 California Northern State
// Championship, 52 RPs in 11 counted matches plus 1 disqualified, ranks on 4.33, not 4.73.

type AllianceKeys = {
  team_keys: number[];
  surrogate_team_keys?: number[];
  dq_team_keys?: number[];
};

export type RankingMatch = {
  elim: boolean;
  status: string;
  result?: { winner?: string | null } | null;
  alliances: { red: AllianceKeys; blue: AllianceKeys };
};

// Played qualification matches in which `team` was disqualified (not as a surrogate).
export function dqCount(team: number, matches: RankingMatch[]): number {
  let n = 0;
  for (const m of matches) {
    if (m.elim || m.status !== "Completed" || !m.result?.winner) continue;
    for (const a of [m.alliances.red, m.alliances.blue]) {
      if (!a.team_keys.includes(team)) continue;
      if ((a.surrogate_team_keys ?? []).includes(team)) continue;
      if ((a.dq_team_keys ?? []).includes(team)) n += 1;
    }
  }
  return n;
}

export function rankingScore(
  team: number,
  qual: { rps?: number | null; count?: number | null } | null | undefined,
  matches: RankingMatch[]
): number {
  const rps = qual?.rps ?? 0;
  const played = (qual?.count ?? 0) + dqCount(team, matches);
  return rps / Math.max(1, played);
}
