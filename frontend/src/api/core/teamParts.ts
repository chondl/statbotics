// Team part boundaries, shared with backend/src/google/team_parts.py and checked
// against `team_part_starts` in backend/tests/data/prepared_files.json.
// Import-free, erasable TypeScript.

export const TEAM_PART_STARTS: number[] = [
  0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000,
];

// The start of the part holding a team; packed B-team ids use num % 65536.
export function teamPartStart(num: number): number {
  const n = num % 65536;
  let start = TEAM_PART_STARTS[0];
  for (const s of TEAM_PART_STARTS) {
    if (s <= n) start = s;
  }
  return start;
}
