import React from "react";

// STUB made by FE-2 so its pages compile before FE-3's TeamIcon lands (contract 5.5).
// FE-3 owns this file: on merge, take FE-3's version whole.

export function useTeamIcon(team: number, year: number): { icon: string | null; white: boolean } {
  return { icon: null, white: false };
}

export function TeamIcon({ team, year, size = 20 }: { team: number; year: number; size?: 16 | 20 | 40 }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block flex-none rounded-sm bg-gray-200"
      style={{ width: size, height: size }}
    />
  );
}

export default TeamIcon;
