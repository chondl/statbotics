import React from "react";

import Link from "next/link";

import { CORRECT_COLOR, INCORRECT_COLOR } from "../constants";
import { EventAlliances } from "../types/data";
import { classnames, formatTeamNumber } from "../utils";
import { chipTitle } from "./matchNames";
import { MatchRowData, winPrediction, winTitle } from "./matchRow";

export const LIGHT_RED = "var(--light-red)";
export const LIGHT_BLUE = "var(--light-blue)";
export const LIGHT_GRAY = "var(--light-gray)";

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

// A match's expected start in the reader's time zone: "Sun, 1:35 PM"; a dash when unknown.
export function formatMatchTime(timestamp: number | null | undefined): string {
  if (!timestamp) return "–";
  const date = new Date(timestamp * 1000);
  const time = date.toLocaleString(undefined, { hour: "numeric", minute: "numeric", hour12: true });
  const text = `${DAYS[date.getDay()]}, ${time}`;
  return text === "Wed, 6:59 PM" ? "–" : text;
}

export const WIN_COLORS = { white: "var(--page)", green: CORRECT_COLOR, red: INCORRECT_COLOR };

// The alliance chip: "A3", or a division's letters; its title names the alliance.
export function AllianceChip({
  chip,
  alliances,
  small,
}: {
  chip: string | null | undefined;
  alliances?: EventAlliances | null;
  small?: boolean;
}) {
  if (!chip) return null;
  const title = chipTitle(chip, alliances);
  return (
    <span
      title={title}
      aria-label={title}
      className={classnames(
        "flex-none box-border rounded border border-gray-400 text-gray-700 text-center",
        small ? "ml-1 text-[11px]" : "mx-1 text-xs"
      )}
      style={{ minWidth: small ? 24 : 26, height: 20, lineHeight: "18px", padding: "0 2px", background: "var(--chip)" }}
    >
      {chip}
    </span>
  );
}

const gridColumns = (hasValue: boolean) =>
  hasValue ? "60px minmax(0,1fr) 44px 46px 46px" : "64px minmax(0,1fr) 46px 48px";

export function PhoneMatchHeader({ valueHeader }: { valueHeader?: string }) {
  return (
    <div
      className="w-full grid items-center text-center text-xs"
      style={{
        gridTemplateColumns: gridColumns(!!valueHeader),
        backgroundColor: LIGHT_GRAY,
        minHeight: 32,
        lineHeight: "14px",
      }}
    >
      <div>Match</div>
      <div>Alliances</div>
      <div>Scores</div>
      <div>Win Pred</div>
      {valueHeader && <div>{valueHeader}</div>}
    </div>
  );
}

const yearOf = (key: string) => (/^\d{4}/.test(key) ? key.slice(0, 4) : null);

// One match, two lines tall, red over blue (spec item 12): the name, the chip and teams of
// each side, the scores (or the expected start), one win prediction cell and at most one
// value column.
export function PhoneMatchRow({
  row,
  perspectiveTeam,
  alliances,
  value,
  onClickHref,
  dots,
  showChips = true,
}: {
  row: MatchRowData;
  perspectiveTeam?: number | null;
  alliances?: EventAlliances | null;
  value?: React.ReactNode;
  onClickHref?: string;
  dots?: { red: number; blue: number } | null;
  showChips?: boolean;
}) {
  const year = yearOf(row.key);
  const played = row.red_score !== null && row.blue_score !== null;
  const win = winPrediction(row, perspectiveTeam ?? null);
  const href = onClickHref ?? (row.key ? `/match/${row.key}` : undefined);
  const hasValue = value !== undefined;

  const side = (color: "red" | "blue") => {
    const teams = color === "red" ? row.red : row.blue;
    const chip = color === "red" ? row.red_alliance : row.blue_alliance;
    const won = played && row.winner === color;
    return (
      <div
        className="flex items-center min-w-0"
        style={{
          gridColumn: 2,
          gridRow: color === "red" ? 1 : 2,
          backgroundColor: color === "red" ? LIGHT_RED : LIGHT_BLUE,
        }}
      >
        {showChips && <AllianceChip chip={chip} alliances={alliances} small />}
        {teams.map((team) => (
          <Link
            key={`${row.key}-${team}`}
            href={year ? `/team/${team}/${year}` : `/team/${team}`}
            className={classnames(
              "flex-1 text-center text-blue-600 hover:text-blue-700",
              won ? "font-bold" : "font-thin",
              team === perspectiveTeam ? "underline" : ""
            )}
            style={{ lineHeight: "32px" }}
          >
            {formatTeamNumber(team)}
          </Link>
        ))}
      </div>
    );
  };

  const score = (color: "red" | "blue") => {
    const n = color === "red" ? row.red_score : row.blue_score;
    const d = dots ? dots[color] : 0;
    return (
      <div
        className="flex justify-center items-center"
        style={{
          gridColumn: 3,
          gridRow: color === "red" ? 1 : 2,
          backgroundColor: color === "red" ? LIGHT_RED : LIGHT_BLUE,
        }}
      >
        <span className={row.winner === color ? "font-bold" : "font-thin"}>{n}</span>
        {d > 0 && <sup style={{ fontSize: 7 }}>{"●".repeat(d)}</sup>}
      </div>
    );
  };

  return (
    <div
      className="w-full grid text-center border-b border-gray-300"
      style={{ gridTemplateColumns: gridColumns(hasValue), gridTemplateRows: "32px 32px" }}
    >
      <div
        className="flex justify-center items-center border-r border-gray-300 px-0.5 text-xs"
        style={{ gridColumn: 1, gridRow: "1 / 3", lineHeight: "15px" }}
      >
        {href ? (
          <Link href={href} className="text-blue-600 hover:text-blue-700">
            {row.name}
          </Link>
        ) : (
          <span>{row.name}</span>
        )}
      </div>
      {side("red")}
      {side("blue")}
      {played ? (
        <>
          {score("red")}
          {score("blue")}
        </>
      ) : (
        <div
          className="flex justify-center items-center italic px-0.5"
          style={{ gridColumn: 3, gridRow: "1 / 3", fontSize: 11, lineHeight: "13px" }}
        >
          {formatMatchTime(row.predicted_time)}
        </div>
      )}
      <div
        className="flex flex-col justify-center items-center text-xs"
        style={{
          gridColumn: 4,
          gridRow: "1 / 3",
          lineHeight: "16px",
          borderLeft: "3px double var(--rule)",
          backgroundColor: WIN_COLORS[win.color],
        }}
        title={winTitle(win)}
        aria-label={winTitle(win)}
      >
        <span>{win.label}</span>
        <span>
          {win.pct}%
        </span>
      </div>
      {hasValue && (
        <div
          className="flex justify-center items-center"
          style={{ gridColumn: 5, gridRow: "1 / 3", borderLeft: "3px double var(--rule)", fontSize: 13 }}
        >
          {value}
        </div>
      )}
    </div>
  );
}

export default PhoneMatchRow;
