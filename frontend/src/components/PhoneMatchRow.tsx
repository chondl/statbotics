// STUB made by FE-4 so the home page builds before FE-2's file lands (contract 5.4).
// FE-2 owns this file: at merge, take FE-2's version. A plain drawing of the phone match
// row: name, red over blue, scores (or the expected start), win prediction.
import React from "react";

import Link from "next/link";

import { EventAlliances } from "../types/data";
import { classnames } from "../utils";
import { MatchRowData, winCell } from "./matchRow";

const GRID = "grid grid-cols-[64px_1fr_46px_52px]";

export function PhoneMatchHeader({ valueHeader }: { valueHeader?: string }) {
  return (
    <div className={classnames(GRID, "bg-gray-100 text-xs text-center items-center min-h-[32px]")}>
      <div>Match</div>
      <div>Alliances</div>
      <div>Scores</div>
      <div>{valueHeader ?? "Win Pred"}</div>
    </div>
  );
}

function clockOf(t: number): [string, string] {
  const d = new Date(t * 1000);
  return [
    d.toLocaleDateString("en-US", { weekday: "short" }),
    d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }),
  ];
}

export function PhoneMatchRow({
  row,
  perspectiveTeam,
  alliances,
  value,
  onClickHref,
}: {
  row: MatchRowData;
  perspectiveTeam?: number | null;
  alliances?: EventAlliances | null;
  value?: React.ReactNode;
  onClickHref?: string;
}) {
  const played = row.red_score !== null && row.blue_score !== null;
  const cell = winCell(row, perspectiveTeam ?? null);
  const color =
    cell.color === "green" ? "bg-[#86CFA3]" : cell.color === "red" ? "bg-[#F77F84]" : "bg-white";
  const side = (s: "red" | "blue") => {
    const teams = s === "red" ? row.red : row.blue;
    const win = row.winner === s;
    return (
      <div
        className={classnames(
          "flex items-center justify-around",
          s === "red" ? "bg-[#FFEEEE]" : "bg-[#EEEEFF]",
          win ? "font-bold" : ""
        )}
      >
        {teams.map((t) => (
          <Link key={t} href={`/team/${t}`} className="text-blue-600 min-w-[40px] text-center">
            {t}
          </Link>
        ))}
      </div>
    );
  };
  const [day, time] = clockOf(row.predicted_time ?? row.time);
  return (
    <div className={classnames(GRID, "grid-rows-[32px_32px] border-t border-gray-300 text-[13px] text-center")}>
      <div className="row-span-2 flex items-center justify-center px-0.5 text-xs leading-4 border-r border-gray-300">
        {onClickHref ? (
          <Link href={onClickHref} className="text-blue-600">
            {row.name}
          </Link>
        ) : (
          row.name
        )}
      </div>
      {side("red")}
      {played ? (
        <div className={classnames("flex items-center justify-center bg-[#FFEEEE]", row.winner === "red" ? "font-bold" : "")}>
          {row.red_score}
        </div>
      ) : (
        <div className="row-span-2 flex flex-col items-center justify-center italic text-[11px] leading-[13px]">
          <span>{day}</span>
          <span>{time}</span>
        </div>
      )}
      <div className={classnames("row-span-2 flex items-center justify-center text-xs border-l-[3px] border-double border-gray-300", value ? "" : color)}>
        {value ?? cell.text}
      </div>
      {side("blue")}
      {played && (
        <div className={classnames("flex items-center justify-center bg-[#EEEEFF]", row.winner === "blue" ? "font-bold" : "")}>
          {row.blue_score}
        </div>
      )}
    </div>
  );
}

export default PhoneMatchRow;
