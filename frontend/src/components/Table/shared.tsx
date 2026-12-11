import React from "react";

import Link from "next/link";

import { CellContext } from "@tanstack/react-table";

import { EPAPercentiles } from "../../types/api";
import { classnames, formatTeamNumber, truncate } from "../../utils";
import { TeamIcon } from "../TeamIcon";
import { PERCENTILE_KEY, RP_KEY, epaColorLevel, isRPColumn, rpColorLevel } from "./colorLevels";

export const TeamLink = ({
  team,
  num,
  year,
  small,
}: {
  team: string;
  num: number;
  year: number;
  small?: boolean;
}) => {
  return (
    <div
      className={classnames(
        "mx-auto h-10 h-full flex justify-center items-center text-sm",
        small ? "w-16 md:w-20" : "w-24 md:w-32"
      )}
    >
      <Link href={`/team/${num}/${year}`} className="text_link">
        {truncate(formatTeamNumber(team), 30)}
      </Link>
    </div>
  );
};

// The Number cell of a team table: the team's icon, then its number, on one line.
export const TeamNumberCell = ({ num, year }: { num: number; year: number }) => (
  <div className="w-14 md:w-[72px] mx-auto flex items-center justify-start gap-1 md:gap-1.5">
    <TeamIcon team={num} year={year} />
    <span>{formatTeamNumber(num)}</span>
  </div>
);

export const EventLink = ({ key, event }: { key: string; event: string }) => {
  if (event === "N/A") {
    return (
      <div className="w-32 md:w-40 mx-auto h-full flex justify-center items-center text-sm">
        {event}
      </div>
    );
  }

  return (
    <div className="w-32 md:w-40 mx-auto h-full flex justify-center items-center text-sm">
      <Link href={`/event/${key}`} className="text_link">
        {truncate(event.toString(), 40)}
      </Link>
    </div>
  );
};

export const CONDITIONAL_COLORS = [
  "text-red-700 bg-red-100",
  "text-gray-800",
  "text-green-800 bg-green-50",
  "text-green-800 bg-green-100",
  "text-blue-800 bg-blue-200",
];

export const getEPAColor = (
  value: number,
  percentileStats: EPAPercentiles,
  multiplier: number = 1,
  reverse: boolean = false
) => {
  // No color when the season has no percentiles for this column.
  const level = epaColorLevel(value, percentileStats, multiplier, reverse);
  return level === null ? "" : CONDITIONAL_COLORS[level];
};

export const getRPColor = (value: number) => CONDITIONAL_COLORS[rpColorLevel(value)];

export const formatCell = (info: CellContext<any, number | string>) => {
  const value = info.getValue();

  return (
    <div className="w-16 md:w-20 mx-auto h-full flex justify-center items-center">{value}</div>
  );
};

export const formatEPACell = (
  percentileStats: EPAPercentiles,
  info: CellContext<any, number | string>,
  disableHighlight: boolean,
  multiplier: number = 1,
  reverse: boolean = false
) => {
  const column = info.column.id;
  const value = info.getValue();

  let color = "";
  if (disableHighlight) {
    color = "";
  } else if (typeof value === "string") {
    color = CONDITIONAL_COLORS[1];
  } else if (isRPColumn(column)) {
    color = getRPColor(value);
  } else {
    color = getEPAColor(value, percentileStats, multiplier, reverse);
  }

  return (
    <div className="w-16 md:w-20 mx-auto h-full flex justify-center items-center">
      <div className={classnames(color, "w-12 px-2 py-1 rounded-lg")}>{info.getValue()}</div>
    </div>
  );
};

export const formatProbCell = (info: CellContext<any, number>) => {
  const value = info.getValue();

  let color = "";
  if (value < 0.05) {
    color = CONDITIONAL_COLORS[1];
  } else if (value < 0.1) {
    color = CONDITIONAL_COLORS[2];
  } else if (value < 0.25) {
    color = CONDITIONAL_COLORS[3];
  } else if (value < 0.5) {
    color = "text-green-800 bg-green-200";
  } else if (value >= 0.5) {
    color = CONDITIONAL_COLORS[4];
  }

  return (
    <div className="w-16 mx-auto h-full flex justify-center items-center">
      <div className={classnames(color, "w-12 px-2 py-1 rounded-lg")}>
        {value ? value.toFixed(2) : ""}
      </div>
    </div>
  );
};

export const formatPercentileCell = (info: CellContext<any, number>, disableHighlight: boolean) => {
  const value = info.getValue();

  let color = "";
  if (disableHighlight) {
  } else if (value < 1 / 3) {
    color = CONDITIONAL_COLORS[3];
  } else if (value > 2 / 3) {
    color = CONDITIONAL_COLORS[0];
  }

  return (
    <div className="w-16 mx-auto h-full flex justify-center items-center">
      <div className={classnames(color, "w-12 px-2 py-1 rounded-lg")}>{value?.toFixed(2)}</div>
    </div>
  );
};

const KeyLine = ({ label, items }: { label: string; items: { level: number; text: string }[] }) => (
  <div className="flex flex-wrap justify-center items-center">
    <p className="text-sm">{label}</p>
    <div className="flex">
      {items.map((item) => (
        <span
          key={item.level}
          className={classnames(
            CONDITIONAL_COLORS[item.level],
            "data p-1 ml-2 rounded lg:rounded-lg flex justify-center items-center"
          )}
        >
          {item.text}
        </span>
      ))}
    </div>
  </div>
);

// The key under tables; `rp` adds the line for RP columns, which use fixed cutoffs.
export const TableKey = ({ rp = false }: { rp?: boolean }) => (
  <div className="w-full flex flex-wrap justify-center items-center gap-x-6 gap-y-2 text-xs mt-4">
    <KeyLine label="Key (Percentile):" items={PERCENTILE_KEY} />
    {rp && <KeyLine label="RP columns:" items={RP_KEY} />}
  </div>
);
