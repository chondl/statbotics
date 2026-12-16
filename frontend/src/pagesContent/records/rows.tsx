// The rows of a Records board: on a computer a table, on a phone one block per record
// (match boards use the site's phone match row). Nothing on a phone scrolls sideways.
import React from "react";
import { BsPlayCircle } from "react-icons/bs";

import Link from "next/link";

import { LIGHT_BLUE, LIGHT_GRAY, LIGHT_RED, PhoneMatchHeader, PhoneMatchRow, WIN_COLORS } from "../../components/PhoneMatchRow";
import { CONDITIONAL_COLORS } from "../../components/Table/shared";
import { matchVideo } from "../../components/quickLinks";
import { epaColorLevel, rpColorLevel } from "../../components/Table/colorLevels";
import { TeamIcon } from "../../components/TeamIcon";
import { canadaOptions, districtOptions, usaOptions } from "../../components/filterConstants";
import { MatchRowData, winCell } from "../../components/matchRow";
import { CURR_YEAR, RP_NAMES } from "../../constants";
import { classnames, formatTeamNumber } from "../../utils";
import { Board } from "./boards";
import {
  Year,
  eventCount,
  matchValueClass,
  recordText,
  signed,
  streakEnd,
  streakSpan,
  valueText,
  weekLabel,
} from "./logic";

export type MatchRecord = MatchRowData & {
  event: string;
  event_name: string;
  week: number;
  elim: boolean;
  video: string | null;
  value: number;
  value_side: "red" | "blue" | null;
  red_value: number | null;
  blue_value: number | null;
};

type Percentiles = { [key: string]: { p99?: number; p90?: number; p75?: number; p25?: number } };

const VALUE_BOX = "bg-green-100 text-green-800";
const fixed1 = (v: number | null | undefined) => (typeof v === "number" ? v.toFixed(1) : "–");
const pct = (v: number | null | undefined) => (typeof v === "number" ? `${v.toFixed(1)}%` : "–");

export function partLabel(part: string, year: number): string {
  if (part === "auto") return "Auto";
  if (part === "teleop") return "Teleop";
  if (part === "endgame") return "Endgame";
  const i = Number(part.replace("rp_", "")) - 1;
  return RP_NAMES[year]?.[i] ?? part;
}

export function regionLabel(row: { kind: string; country: string; state: string | null }): string {
  if (row.kind !== "state" || !row.state) return row.country;
  const options = row.country === "Canada" ? canadaOptions : usaOptions;
  return options.find((o) => o.value === row.state)?.label ?? row.state;
}

export function districtLabel(district: string | null): string {
  if (district === null) return "Regional teams";
  return districtOptions.find((o) => o.value === district)?.label ?? district.toUpperCase();
}

const th = "px-2 py-2 font-bold border-b-2 border-gray-800 whitespace-nowrap";
const td = "px-2 py-1 text-center";

function TeamCell({ team, year }: { team: number; year: Year }) {
  return (
    <span className="inline-flex items-center gap-2 align-middle">
      <TeamIcon team={team} year={year === "all" ? CURR_YEAR : year} size={20} />
      {formatTeamNumber(team)}
    </span>
  );
}

const teamHref = (team: number, year: Year) => (year === "all" ? `/team/${team}` : `/team/${team}/${year}`);

// ---------- Match boards ----------

// The phone row's value column is 44 px: a word of the header longer than six letters
// ("Combined", "Endgame") may break with a hyphen (a soft hyphen in its middle) rather
// than spill past the board's edge.
const phoneHeader = (header: string) =>
  header
    .split(" ")
    .map((w) => (w.length > 6 ? `${w.slice(0, Math.ceil(w.length / 2))}­${w.slice(Math.ceil(w.length / 2))}` : w))
    .join(" ");

export function MatchBoardRows({ board, rows, year }: { board: Board; rows: MatchRecord[]; year: Year }) {
  return (
    <>
      <div className="hidden md:block overflow-x-auto">
        <table className="w-full text-sm text-center border-collapse">
          <thead>
            <tr>
              <th className={th} style={{ backgroundColor: LIGHT_GRAY }}>
                {board.valueHeader}
              </th>
              <th className={th}>Video</th>
              <th className={th}>Match</th>
              <th className={th} colSpan={2}>
                Teams
              </th>
              <th className={th}>Scores</th>
              <th className={th}>Score Preds</th>
              <th className={th}>Win Pred</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <DesktopMatchRow key={`${row.key}-${i}`} board={board} row={row} rank={i + 1} year={year} />
            ))}
          </tbody>
        </table>
      </div>
      <div className="md:hidden w-full">
        <PhoneMatchHeader valueHeader={phoneHeader(board.valueHeader)} />
        {rows.map((row, i) => (
          <div key={`${row.key}-${i}`}>
            <div className="flex items-center gap-1 px-1 pt-2 pb-1 text-sm min-w-0">
              <span className="font-bold flex-none">{i + 1}.</span>
              <span className="truncate min-w-0">{row.event_name}</span>
            </div>
            <PhoneMatchRow
              row={row}
              showChips={false}
              value={<span className={classnames("w-full h-full flex items-center justify-center", matchValueClass(row.value_side))}>{valueText(board, row, "all")}</span>}
            />
          </div>
        ))}
      </div>
    </>
  );
}

function DesktopMatchRow({ board, row, rank, year }: { board: Board; row: MatchRecord; rank: number; year: Year }) {
  const win = winCell(row, null);
  const video = matchVideo(row.video);
  const teams = (color: "red" | "blue") => (
    <td className="px-1" style={{ backgroundColor: color === "red" ? LIGHT_RED : LIGHT_BLUE }}>
      <div className="flex justify-around gap-1">
        {(color === "red" ? row.red : row.blue).map((t) => (
          <Link
            key={t}
            href={teamHref(t, year)}
            className={classnames("text-blue-600 hover:text-blue-700", row.winner === color ? "font-bold" : "font-thin")}
          >
            {formatTeamNumber(t)}
          </Link>
        ))}
      </div>
    </td>
  );
  const pair = (red: React.ReactNode, blue: React.ReactNode, boldRed: boolean, boldBlue: boolean) => (
    <td className="p-0">
      <div className="flex flex-col">
        <span className={boldRed ? "font-bold" : "font-thin"} style={{ backgroundColor: LIGHT_RED }}>
          {red}
        </span>
        <span className={boldBlue ? "font-bold" : "font-thin"} style={{ backgroundColor: LIGHT_BLUE }}>
          {blue}
        </span>
      </div>
    </td>
  );
  return (
    <tr className="border-b border-gray-300">
      <td className={classnames(td, matchValueClass(row.value_side), "whitespace-nowrap")}>
        {rank}. {valueText(board, row, "all")}
      </td>
      <td className={td}>
        {video && (
          <a href={video} target="_blank" rel="noopener noreferrer" aria-label="Video on YouTube">
            <BsPlayCircle className="inline text-blue-600 hover:text-blue-700" />
          </a>
        )}
      </td>
      <td className={classnames(td, "text-xs lg:text-sm leading-tight")}>
        <Link href={`/match/${row.key}`} className="text-blue-600 hover:text-blue-700">
          {row.event_name}
          <br />
          {row.name}
        </Link>
      </td>
      <td className="p-0" colSpan={2}>
        <table className="w-full">
          <tbody>
            <tr>{teams("red")}</tr>
            <tr>{teams("blue")}</tr>
          </tbody>
        </table>
      </td>
      {pair(row.red_score, row.blue_score, row.winner === "red", row.winner === "blue")}
      {pair(
        fixed1(row.red_score_pred),
        fixed1(row.blue_score_pred),
        row.pred_winner === "red",
        row.pred_winner === "blue"
      )}
      <td className={td} style={{ backgroundColor: WIN_COLORS[win.color] }} title={win.title}>
        {win.text}
      </td>
    </tr>
  );
}

// ---------- Team boards ----------

// `nowrap`: the cell's text is kept on one line.
type Column<R> = { header: string; cell: (row: R) => React.ReactNode; value?: boolean; nowrap?: boolean };

function epaCell(v: number | null | undefined, stats: Percentiles[string] | undefined) {
  if (typeof v !== "number") return "–";
  const level = epaColorLevel(v, stats);
  return (
    <span className={classnames("inline-block min-w-[3rem] px-2 py-1 rounded-lg", level === null ? "" : CONDITIONAL_COLORS[level])}>
      {v.toFixed(1)}
    </span>
  );
}

function partCell(row: any, part: string, percentiles: Percentiles) {
  const v = row.parts?.[part];
  if (typeof v !== "number") return "–";
  if (part.startsWith("rp_")) {
    return <span className={classnames("inline-block min-w-[3rem] px-2 py-1 rounded-lg", CONDITIONAL_COLORS[rpColorLevel(v)])}>{v.toFixed(2)}</span>;
  }
  return epaCell(v, percentiles[`${part}_points`]);
}

// The phone row's detail: the streak's events and their count.
function eventsSpan(row: any, names: { [key: string]: string }) {
  if (!row.streak) return "–";
  return `${streakSpan(names, row)} (${eventCount(row.streak_events)})`;
}

// A Win streaks First Match or Last Match cell, as the match boards' Match column: the
// event's name, the match's name under it, the cell linking to the match.
function streakEndCell(row: any, end: "first" | "last", names: { [key: string]: string }) {
  if (!row.streak) return "–";
  const e = streakEnd(names, row, end);
  return (
    <Link href={e.href} className="inline-block text-xs lg:text-sm leading-tight text-blue-600 hover:text-blue-700">
      {e.event}
      <br />
      {e.match}
    </Link>
  );
}

function teamColumns(board: Board, variant: string, year: Year, file: any): Column<any>[] {
  const allTime = year === "all";
  // A season's team file carries the season's percentiles; All time has no EPA column.
  const percentiles: Percentiles = allTime ? {} : file.percentiles;
  const off = variant === "offseason";
  const epa: Column<any>[] = allTime ? [] : [{ header: "EPA", cell: (r) => epaCell(r.epa, percentiles.total_points) }];
  const record = (r: any) => recordText(off ? r.off : r);
  const valueCol = (header: string): Column<any> => ({ header, cell: (r) => valueText(board, r, variant), value: true });
  switch (board.key) {
    case "best_records":
      return [
        ...epa,
        { header: "Record", cell: record },
        { header: "Matches", cell: (r) => (off ? r.off.matches : r.matches) },
        valueCol("Win Rate"),
      ];
    case "win_rate_vs_expected":
      return [
        ...epa,
        { header: "Record", cell: record },
        { header: "Won", cell: (r) => pct(r.win_rate) },
        { header: "Expected", cell: (r) => pct(r.expected) },
        valueCol("Gap"),
        { header: "Extra Wins", cell: (r) => signed(r.extra_wins, 1) },
      ];
    case "win_streaks":
      return [
        ...epa,
        {
          header: "Length",
          value: true,
          cell: (r) => (
            <>
              {r.streak}
              {r.running && <span className="ml-1 text-xs">running</span>}
            </>
          ),
        },
        { header: "First Match", cell: (r) => streakEndCell(r, "first", file.event_names) },
        { header: "Last Match", cell: (r) => streakEndCell(r, "last", file.event_names) },
        // "4 events" stays on one line.
        { header: "Events", cell: (r) => (r.streak ? eventCount(r.streak_events) : "–"), nowrap: true },
      ];
    case "most_matches":
      return [
        ...epa,
        valueCol("Matches"),
        { header: "Events", cell: (r) => (off ? r.off.events : r.events) },
        { header: "Record", cell: record },
      ];
    case "epa_leaders":
      if (variant === "total") return [valueCol("EPA")];
      return [
        { header: `${partLabel(variant, year as number)} EPA`, cell: (r) => partCell(r, variant, percentiles), value: true },
        { header: "Total EPA", cell: (r) => epaCell(r.epa, percentiles.total_points) },
      ];
    case "most_improved":
      return [
        { header: "Percentile", cell: (r) => `${fixed1(r.improved?.pct_start)} to ${fixed1(r.improved?.pct_now)}` },
        { header: "EPA", cell: (r) => `${fixed1(r.improved?.epa_start)} to ${fixed1(r.improved?.epa_now)}` },
        valueCol("Score"),
      ];
    default:
      throw new Error(`records: ${board.key} is not a team board`);
  }
}

// The phone row's second line after the name, and the small text at its right.
function teamPhoneDetail(board: Board, variant: string, r: any, file: any): { detail: string; side: string | null } {
  const off = variant === "offseason";
  switch (board.key) {
    case "best_records":
      return { detail: recordText(off ? r.off : r), side: null };
    case "win_rate_vs_expected":
      return { detail: recordText(r), side: `won ${pct(r.win_rate)}\nexpected ${pct(r.expected)}` };
    case "win_streaks":
      return { detail: eventsSpan(r, file.event_names), side: r.running ? "running" : null };
    case "most_matches": {
      const rec = off ? r.off : r;
      return { detail: `${recordText(rec)} at ${rec.events} events`, side: null };
    }
    case "epa_leaders":
      return { detail: variant === "total" ? "" : `Total EPA ${fixed1(r.epa)}`, side: null };
    case "most_improved":
      return {
        detail: `${fixed1(r.improved?.pct_start)} to ${fixed1(r.improved?.pct_now)} percentile`,
        side: null,
      };
    default:
      return { detail: "", side: null };
  }
}

export function TeamBoardRows({
  board,
  variant,
  rows,
  year,
  file,
}: {
  board: Board;
  variant: string;
  rows: any[];
  year: Year;
  file: any;
}) {
  const columns = teamColumns(board, variant, year, file);
  return (
    <>
      <div className="hidden md:block overflow-x-auto">
        <table className="w-full text-sm text-center border-collapse">
          <thead>
            <tr>
              <th className={th}>#</th>
              <th className={th}>Number</th>
              <th className={th}>Name</th>
              {columns.map((c) => (
                <th key={c.header} className={th}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={r.team} className="hover:bg-blue-100" style={{ height: 48 }}>
                <td className={td}>{i + 1}</td>
                <td className={td}>
                  <TeamCell team={r.team} year={year} />
                </td>
                <td className={td}>
                  <Link href={teamHref(r.team, year)} className="text-blue-500 underline">
                    {r.name}
                  </Link>
                </td>
                {columns.map((c) => (
                  <td
                    key={c.header}
                    className={classnames(td, c.value && "font-bold text-green-800", c.nowrap && "whitespace-nowrap")}
                  >
                    {c.cell(r)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="md:hidden w-full border-t-2 border-gray-800">
        {rows.map((r, i) => {
          const { detail, side } = teamPhoneDetail(board, variant, r, file);
          return (
            <PhoneRow
              key={r.team}
              href={teamHref(r.team, year)}
              rank={i + 1}
              title={<TeamCell team={r.team} year={year} />}
              detail={detail ? `${r.name} · ${detail}` : r.name}
              side={side}
              value={valueText(board, r, variant)}
            />
          );
        })}
      </div>
    </>
  );
}

// One record on a phone: rank, two lines (a bold title, a shortened detail), small text at
// the right, and the value in its green box. The whole row opens its page.
function PhoneRow({
  href,
  rank,
  title,
  detail,
  side,
  value,
  valueClass = VALUE_BOX,
}: {
  href: string;
  rank: number;
  title: React.ReactNode;
  detail: string;
  side?: string | null;
  value: string;
  valueClass?: string;
}) {
  return (
    <Link href={href} className="flex items-center gap-2 min-h-[56px] py-1.5 border-b border-gray-200 min-w-0">
      <span className="w-6 flex-none text-right text-sm text-gray-600">{rank}</span>
      <div className="flex-grow min-w-0">
        <div className="flex items-center gap-1.5 font-bold min-w-0 truncate">{title}</div>
        <div className="text-[13px] text-gray-600 truncate">{detail}</div>
      </div>
      {side && <div className="flex-none text-right text-[13px] leading-[18px] text-gray-600 whitespace-pre-line">{side}</div>}
      <span className={classnames("flex-none min-w-[60px] px-1 py-1.5 text-center rounded-lg", valueClass)}>{value}</span>
    </Link>
  );
}

// ---------- Event and region boards ----------

const place = (r: { city?: string | null; state?: string | null; country?: string | null }) =>
  [r.city, r.state, r.country].filter((x) => x).join(", ");

export function EventBoardRows({
  board,
  variant,
  rows,
  year,
  file,
}: {
  board: Board;
  variant: string;
  rows: any[];
  year: number;
  file: any;
}) {
  const median: number | null = board.key === "unpredictable_events" ? file.accuracy_median[variant] : null;
  const below = (r: any) => median !== null && r.accuracy < median;
  const bestTeam = (r: any) => (
    <Link href={teamHref(r.team, year)} className="text-blue-500 underline">
      {formatTeamNumber(r.team)} {r.name}
    </Link>
  );
  let columns: Column<any>[];
  let phone: (r: any) => { href: string; title: React.ReactNode; detail: string };
  switch (board.key) {
    case "unpredictable_events":
      columns = [
        {
          header: "Event",
          cell: (r) => (
            <Link href={`/event/${r.event}`} className="text-blue-500 underline">
              {r.name}
            </Link>
          ),
        },
        { header: "Week", cell: (r) => weekLabel(r.week) },
        { header: "Location", cell: place },
        { header: "Teams", cell: (r) => r.teams },
        { header: "Matches", cell: (r) => r.matches },
        { header: "Picks Right", cell: (r) => r.correct },
        { header: "Accuracy", cell: (r) => valueText(board, r, variant), value: true },
      ];
      phone = (r) => ({
        href: `/event/${r.event}`,
        title: <span className="truncate">{r.name}</span>,
        detail: `${weekLabel(r.week)} · ${r.correct} of ${r.matches} matches picked right`,
      });
      break;
    case "best_team_by_region":
      columns = [
        { header: "Region", cell: regionLabel },
        { header: "Team", cell: bestTeam },
        { header: "EPA", cell: (r) => valueText(board, r, variant), value: true },
        { header: "Teams", cell: (r) => r.teams },
      ];
      phone = (r) => ({
        href: teamHref(r.team, year),
        title: <span className="truncate">{regionLabel(r)}</span>,
        detail: `${formatTeamNumber(r.team)} ${r.name} · ${r.teams} teams`,
      });
      break;
    case "strongest_countries":
      columns = [
        { header: "Country", cell: (r) => r.country },
        { header: "Teams", cell: (r) => r.teams },
        { header: "Best 8", cell: (r) => valueText(board, r, variant), value: true },
        { header: "Median EPA", cell: (r) => fixed1(r.median) },
        { header: "Best Team", cell: bestTeam },
      ];
      phone = (r) => ({
        href: teamHref(r.team, year),
        title: <span className="truncate">{r.country}</span>,
        detail: `${r.teams} teams · median ${fixed1(r.median)} · best ${formatTeamNumber(r.team)}`,
      });
      break;
    case "districts_vs_regionals":
      columns = [
        { header: "District", cell: (r) => districtLabel(r.district) },
        { header: "Teams", cell: (r) => r.teams },
        { header: "Median EPA", cell: (r) => valueText(board, r, variant), value: true },
        { header: "Best 8", cell: (r) => fixed1(r.best8) },
        { header: "Best Team", cell: bestTeam },
        { header: "Top 100", cell: (r) => r.top100 },
      ];
      phone = (r) => ({
        href: teamHref(r.team, year),
        title: <span className="truncate">{districtLabel(r.district)}</span>,
        detail: `${r.teams} teams · best 8 ${fixed1(r.best8)} · top 100: ${r.top100}`,
      });
      break;
    default:
      throw new Error(`records: ${board.key} is not an event or region board`);
  }
  const redBox = "bg-red-100 text-red-700";
  return (
    <>
      <div className="hidden md:block overflow-x-auto">
        <table className="w-full text-sm text-center border-collapse">
          <thead>
            <tr>
              <th className={th}>#</th>
              {columns.map((c) => (
                <th key={c.header} className={th}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="hover:bg-blue-100" style={{ height: 48 }}>
                <td className={td}>{i + 1}</td>
                {columns.map((c) => (
                  <td key={c.header} className={td}>
                    {c.value ? (
                      <span className={classnames("inline-block min-w-[3rem] px-2 py-1 rounded-lg", below(r) ? redBox : VALUE_BOX)}>
                        {c.cell(r)}
                      </span>
                    ) : (
                      c.cell(r)
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="md:hidden w-full border-t-2 border-gray-800">
        {rows.map((r, i) => {
          const p = phone(r);
          return (
            <PhoneRow
              key={i}
              href={p.href}
              rank={i + 1}
              title={p.title}
              detail={p.detail}
              value={valueText(board, r, variant)}
              valueClass={below(r) ? redBox : VALUE_BOX}
            />
          );
        })}
      </div>
    </>
  );
}
