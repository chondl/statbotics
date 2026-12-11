// The EPA each team starts a simulation run with (choice 4: the Simulation tab's EPA
// column shows the EPA the run used). Import-free, erasable TypeScript; used by the
// simulation worker and by the tab's table, so the two cannot disagree.

type SimTeamEvent = {
  team: number;
  epa?: { breakdown?: { total_points?: number | null }; stats?: { start?: number | null } };
};
type SimMatch = { key: string; elim: boolean; match_number: number };
type SimTeamMatch = {
  team: number;
  match: string;
  elim: boolean;
  epa: number;
  post_epa?: number | null;
};

// A team's EPA before the event: its EPA on arrival, else its EPA here.
export function startEPA(teamEvent: SimTeamEvent): number {
  return teamEvent?.epa?.stats?.start || teamEvent?.epa?.breakdown?.total_points || 0;
}

// Each team's EPA at the starting point `index` (the number of qualification matches, in
// match order, kept with their real results): its EPA after the last of those it played;
// before any, its EPA on arrival. A negative index is "Before Schedule Release".
export function simulationEPAs(
  teamEvents: SimTeamEvent[],
  matches: SimMatch[],
  teamMatches: SimTeamMatch[],
  index: number
): Record<number, number> {
  const out: Record<number, number> = {};
  for (const te of teamEvents) out[te.team] = startEPA(te);
  const quals = matches.filter((m) => !m.elim).sort((a, b) => a.match_number - b.match_number);
  const kept = new Set(quals.slice(0, Math.max(0, index)).map((m) => m.key));
  const ordered = new Map(quals.map((m, i) => [m.key, i]));
  teamMatches
    .filter((tm) => !tm.elim && kept.has(tm.match))
    .sort((a, b) => (ordered.get(a.match) ?? 0) - (ordered.get(b.match) ?? 0))
    .forEach((tm) => {
      out[tm.team] = tm.post_epa ?? tm.epa;
    });
  return out;
}
