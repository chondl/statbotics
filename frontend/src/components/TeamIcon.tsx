// STUB made by FE-4 so the home page builds before FE-3's file lands (contract 5.5).
// FE-3 owns this file: at merge, take FE-3's version. This stub draws the placeholder only.
import React from "react";

export function useTeamIcon(team: number, year: number): { icon: string | null; white: boolean } {
  return { icon: null, white: false };
}

export function TeamIcon({ team, year, size }: { team: number; year: number; size?: 16 | 20 | 40 }) {
  const px = size ?? 20;
  return (
    <span
      aria-hidden="true"
      className="inline-block flex-none rounded-sm bg-gray-100 align-middle"
      style={{ width: px, height: px, boxShadow: "inset 0 0 0 1px rgba(0,0,0,.08)" }}
    />
  );
}

export default TeamIcon;
