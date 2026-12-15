// The All records view: one card per board offered, under its board group, naming the
// board and its record holder with the value in a green box (from records/{year}/holders).
import React from "react";

import Link from "next/link";

import { TeamIcon } from "../../components/TeamIcon";
import { formatTeamNumber } from "../../utils";
import { Board, GROUPS } from "./boards";
import { Params, ParamsContext, boardsOf, edgeLine, hrefFor, recordText, valueText, weekLabel } from "./logic";
import { districtLabel, partLabel, regionLabel } from "./rows";

type Holder = { variant: string; row: any | null; count: number };
export type HoldersFile = {
  year: number;
  breakdown: boolean;
  played: boolean;
  event_names: { [key: string]: string };
  holders: { [board: string]: Holder };
};

const sideClass = (side: string | null) => (side === "red" ? "text-red-500" : side === "blue" ? "text-blue-600" : "");

// The holder's two lines under the board's name.
function holderLines(board: Board, h: Holder, file: HoldersFile): { first: React.ReactNode; second: string } {
  const r = h.row;
  const year = file.year;
  const team = (
    <span className="inline-flex items-center gap-1.5 min-w-0">
      <TeamIcon team={r.team} year={year} size={20} />
      <span className="truncate">
        {formatTeamNumber(r.team)} {r.name}
      </span>
    </span>
  );
  if (board.group === "match") {
    const side = r.value_side ?? r.winner;
    const teams = (side === "blue" ? r.blue : r.red).map(formatTeamNumber).join("  ");
    let first: React.ReactNode = <span className={sideClass(side)}>{teams}</span>;
    if (board.key === "combined_score") {
      first = (
        <>
          <span className="text-red-500">{r.red_value}</span> + <span className="text-blue-600">{r.blue_value}</span>
        </>
      );
    } else if (board.key === "upsets" || board.key === "blowouts") {
      const [won, lost] = r.winner === "red" ? [r.red_score, r.blue_score] : [r.blue_score, r.red_score];
      first = (
        <>
          <span className={sideClass(r.winner)}>{teams}</span>{" "}
          <span className="text-gray-500">
            won {won}–{lost}
          </span>
        </>
      );
    } else if (board.key === "closest_playoff") {
      first = (
        <>
          {r.red_score}–{r.blue_score}, <span className={sideClass(r.winner)}>{r.winner}</span> won
        </>
      );
    }
    return { first, second: `${r.event_name} · ${r.name}` };
  }
  switch (board.key) {
    case "best_records":
      return { first: team, second: recordText(r) };
    case "win_rate_vs_expected":
      return { first: team, second: `won ${r.win_rate.toFixed(1)}%, expected ${r.expected.toFixed(1)}%` };
    case "win_streaks": {
      const a = file.event_names[r.streak_first_event] ?? r.streak_first_event;
      const b = file.event_names[r.streak_last_event] ?? r.streak_last_event;
      return { first: team, second: `${a === b ? a : `${a} to ${b}`}${r.running ? ", running" : ""}` };
    }
    case "most_matches":
      return { first: team, second: `${recordText(r)} at ${r.events} events` };
    case "epa_leaders":
      return { first: team, second: h.variant === "total" ? "Total EPA" : `${partLabel(h.variant, year)} EPA` };
    case "most_improved":
      return { first: team, second: `Percentile ${r.improved.pct_start.toFixed(1)} to ${r.improved.pct_now.toFixed(1)}` };
    case "unpredictable_events":
      return { first: r.name, second: `${weekLabel(r.week)} · ${r.correct} of ${r.matches} matches picked right` };
    case "best_team_by_region":
      return { first: team, second: `${regionLabel(r)}, first of ${h.count} regions` };
    case "strongest_countries":
      return { first: r.country, second: `${r.teams} teams, best ${formatTeamNumber(r.team)} ${r.name}` };
    case "districts_vs_regionals":
      return { first: districtLabel(r.district), second: `${r.teams} teams, median EPA` };
    default:
      throw new Error(`records: no card for ${board.key}`);
  }
}

function Card({ board, holder, file, href }: { board: Board; holder: Holder; file: HoldersFile; href: string }) {
  const edge = holder.row === null ? edgeLine(file, board, 0, file.year) : null;
  const lines = holder.row === null ? null : holderLines(board, holder, file);
  return (
    <Link href={href} className="block min-w-0 border border-gray-200 rounded-md px-3.5 py-3 hover:bg-blue-50">
      <div className="flex justify-between items-baseline gap-2 mb-2.5">
        <span className="font-bold text-blue-600">{board.title}</span>
        <span className="text-gray-400 text-lg">›</span>
      </div>
      <div className="flex items-center gap-3 min-w-0">
        <span className="flex-none min-w-[68px] h-9 px-2 rounded-lg bg-green-100 text-green-800 text-lg inline-flex items-center justify-center whitespace-nowrap">
          {holder.row === null ? "–" : valueText(board, holder.row, holder.variant)}
        </span>
        <div className="min-w-0 text-sm leading-[19px]">
          {lines ? (
            <>
              <div className="truncate">{lines.first}</div>
              <div className="truncate text-[13px] text-gray-500">{lines.second}</div>
            </>
          ) : (
            <div className="text-gray-600">{edge ?? "None yet"}</div>
          )}
        </div>
      </div>
    </Link>
  );
}

export default function AllRecords({ file, params, ctx }: { file: HoldersFile; params: Params; ctx: ParamsContext }) {
  const offered = boardsOf(file.breakdown);
  return (
    <div className="w-full">
      {GROUPS.map(({ group, label }) => (
        <section key={group} className="mt-6">
          <h2 className="text-xl md:text-2xl font-bold mt-4 mb-3">{label}</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-2 md:gap-3">
            {offered
              .filter((b) => b.group === group)
              .map((b) => {
                const holder = file.holders[b.key];
                if (!holder) throw new Error(`records: the holders file has no entry for ${b.key}`);
                return <Card key={b.key} board={b} holder={holder} file={file} href={hrefFor(b, params, ctx)} />;
              })}
          </div>
        </section>
      ))}
    </div>
  );
}
