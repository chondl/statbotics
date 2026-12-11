import React, { useMemo, useState } from "react";

import { EVENT_ROWS_PER_PAGE } from "../../../components/Table/rowsPerPage";
import Link from "next/link";

import { createColumnHelper } from "@tanstack/react-table";

import { BarChartNoLegend } from "../../../components/Figures/Bar";
import TitleLine from "../../../components/Help/TitleLine";
import InsightsTable from "../../../components/Table/InsightsTable";
import { formatCell, formatEPACell } from "../../../components/Table/shared";
import { TeamIcon } from "../../../components/TeamIcon";
import { EventAlliances, EventData } from "../../../types/data";
import { formatTeamNumber, round } from "../../../utils";
import {
  UNDERWAY_LINE,
  WAITING_HEAD,
  WAITING_SUB,
  allianceRows,
  selectionUnderway,
  waitingLine,
} from "./playoffState";

// Weird naming to use in the BarChart
export type AllianceInsights = {
  rank: string;
  team1: number | null;
  team2: number | null;
  team3: number | null;
  team4: number | null;
  win_event: string | null;
  total_epa: number;
  "Captain EPA": number | null;
  "First Pick EPA": number | null;
  "Second Pick EPA": number | null;
  "Third Pick EPA": number | null;
  record: string | null;
};

const columnHelper = createColumnHelper<AllianceInsights>();

const DASH = "–";
const oneDecimal = (v: number | null) => (v === null ? null : round(v, 1));

// Each team's EPA after qualifications, which the playoff predictions use. Files written
// before the round keep today's figure, the team's latest EPA.
function epaByTeam(data: EventData): { [team: number]: number | null } {
  const reprocessed = data.alliances !== undefined;
  const out: { [team: number]: number | null } = {};
  data?.team_events?.forEach((te) => {
    const latest = te?.epa?.breakdown?.total_points ?? te?.epa?.total_points ?? null;
    out[te.team] = reprocessed ? te?.epa?.stats?.pre_elim ?? latest : latest;
  });
  return out;
}

const AlliancesSection = ({
  year,
  eventId,
  data,
  alliances,
}: {
  year: number;
  eventId: string;
  data: EventData;
  alliances: EventAlliances | null;
}) => {
  const [disableHighlight, setDisableHighlight] = useState(false);

  const rows = useMemo(
    () => (alliances ? allianceRows(alliances, epaByTeam(data)) : []),
    [alliances, data]
  );
  const anyPlayoff = (data?.matches ?? []).some((m) => m.elim);
  const underway = selectionUnderway(alliances, data?.event?.playoff_type, anyPlayoff);
  const showWinEvent = rows.some((r) => r.winEvent !== null);
  const division = !!alliances?.division;

  const tableData: AllianceInsights[] = rows.map((r) => ({
    rank: r.label,
    team1: r.teams[0],
    team2: r.teams[1],
    team3: r.teams[2],
    team4: r.teams[3],
    win_event: r.winEvent,
    total_epa: r.total,
    "Captain EPA": oneDecimal(r.epas[0]),
    "First Pick EPA": oneDecimal(r.epas[1]),
    "Second Pick EPA": oneDecimal(r.epas[2]),
    "Third Pick EPA": oneDecimal(r.epas[3]),
    record: r.record,
  }));

  const columns = useMemo<any>(() => {
    const teamCell = (info) => {
      const team = info.getValue();
      if (!team) return "";
      return (
        <div className="mx-auto h-full flex justify-center items-center gap-1 text-sm w-20 md:w-24">
          <TeamIcon team={team} year={year} size={20} />
          <Link href={`/team/${team}/${year}`} className="text_link">
            {formatTeamNumber(team)}
          </Link>
        </div>
      );
    };
    const epaCell = (info) =>
      info.getValue() === null || info.getValue() === undefined ? (
        <div className="w-16 md:w-20 mx-auto h-full flex justify-center items-center">{DASH}</div>
      ) : (
        formatEPACell(data.year.percentiles.total_points, info, disableHighlight)
      );
    return [
      columnHelper.accessor("rank", {
        cell: (info) => formatCell(info),
        header: division ? "Division" : "Alliance",
      }),
      columnHelper.accessor("team1", { cell: teamCell, header: "Captain" }),
      columnHelper.accessor("team2", { cell: teamCell, header: "Pick 1" }),
      columnHelper.accessor("team3", { cell: teamCell, header: "Pick 2" }),
      columnHelper.accessor("team4", { cell: teamCell, header: "Pick 3" }),
      showWinEvent &&
        columnHelper.accessor("win_event", {
          cell: (info) => (
            <div className="w-16 md:w-20 mx-auto h-full flex justify-center items-center font-bold">
              {info.getValue() ?? DASH}
            </div>
          ),
          header: "Win Event",
        }),
      columnHelper.accessor("total_epa", {
        cell: (info) =>
          formatEPACell(data.year.percentiles.total_points, info, disableHighlight, 2.5),
        header: "Total EPA",
      }),
      columnHelper.accessor("Captain EPA", { cell: epaCell, header: "Captain EPA" }),
      columnHelper.accessor("First Pick EPA", { cell: epaCell, header: "Pick 1 EPA" }),
      columnHelper.accessor("Second Pick EPA", { cell: epaCell, header: "Pick 2 EPA" }),
      columnHelper.accessor("Third Pick EPA", { cell: epaCell, header: "Pick 3 EPA" }),
      year !== 2015 &&
        columnHelper.accessor("record", {
          cell: (info) => (
            <div className="w-16 md:w-20 mx-auto h-full flex justify-center items-center">
              {info.getValue() ?? DASH}
            </div>
          ),
          header: "Record",
        }),
    ].filter(Boolean);
  }, [year, data.year, disableHighlight, division, showWinEvent]);

  const heading = (
    <TitleLine
      title={<span className="text-2xl font-bold">Alliance Insights</span>}
      panel="event.alliances"
    />
  );

  if (rows.length === 0) {
    return (
      <div className="w-full h-auto flex flex-col px-2">
        <div className="w-full mb-4">{heading}</div>
        <div className="max-w-2xl border border-gray-200 rounded-lg p-4 bg-gray-50" role="status">
          <p className="mb-2">
            <strong>{WAITING_HEAD}</strong> {WAITING_SUB}
          </p>
          <p className="text-sm text-gray-600">{waitingLine(data?.event?.playoff_type)}</p>
        </div>
      </div>
    );
  }

  const chartData = tableData.map((r) => ({
    rank: r.rank,
    "Captain EPA": r["Captain EPA"] ?? 0,
    "First Pick EPA": r["First Pick EPA"] ?? 0,
    "Second Pick EPA": r["Second Pick EPA"] ?? 0,
  }));

  return (
    <div className="w-full h-auto flex flex-col justify-center items-center px-2">
      <div className="w-full mb-4">{heading}</div>
      {underway && (
        <div className="w-full mb-4 text-gray-700" role="status">
          {UNDERWAY_LINE}
        </div>
      )}
      <InsightsTable
        title={"Alliance Insights"}
        rowsPerPage={EVENT_ROWS_PER_PAGE}
        data={tableData}
        columns={columns}
        searchCols={["team1", "team2", "team3", "team4"]}
        csvFilename={`${eventId}_alliance_insights.csv`}
        toggleDisableHighlight={() => setDisableHighlight(!disableHighlight)}
      />
      <div className="h-4" />
      <div className="w-full text-2xl font-bold pt-8 mb-4 border-t-2 border-gray-300">
        Alliance Bar Chart
      </div>
      <BarChartNoLegend
        data={chartData}
        indexBy="rank"
        keys={["Captain EPA", "First Pick EPA", "Second Pick EPA"]}
      />
    </div>
  );
};

export default AlliancesSection;
