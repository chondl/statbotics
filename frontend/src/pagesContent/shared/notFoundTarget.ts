// Where the 404 page sends a one-word address ("/254", "/2026cancmp", "/2026cancmp_qm1"):
// only an address shaped like a team number, an event key or a match key, so that a
// mistyped address ("/tems") stays on "Page not found". Import-free, erasable TypeScript.

const TEAM = /^\d{1,5}$/;
const EVENT = /^\d{4}[a-z][a-z0-9]*$/;
const MATCH = /^\d{4}[a-z][a-z0-9]*_(qm|ef|qf|sf|f)\d+(m\d+)?$/;

export function oneWordTarget(segments: string[]): string | null {
  if (segments.length !== 1) return null;
  const word = segments[0].toLowerCase();
  if (TEAM.test(word)) return `/team/${word}`;
  if (MATCH.test(word)) return `/match/${word}`;
  if (EVENT.test(word)) return `/event/${word}`;
  return null;
}
