"use client";

import { EVENT_ROWS_PER_PAGE } from "../../../components/Table/rowsPerPage";
import React, { useMemo } from "react";
import Select from "react-select";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";

import HelpButton from "../../../components/Help/HelpButton";
import BreakdownTable from "../../../components/Table/BreakdownTable";
import {
  BREAKDOWN_YEARS,
  CURR_YEAR,
  RP_NAMES,
  divisionToMainEvent,
  mainEventToDivisions,
} from "../../../constants";
import { localDate } from "../../../dates/beingPlayed";
import { EventData } from "../../../types/data";
import TabLoading from "../../shared/tabLoading";
import TabsSection from "../../shared/tabs";
import InsightsTable from "./insightsTable";
import { legacyAlliances, playoffTabs } from "./playoffState";

// The later tabs' code loads when the tab is first opened; the Simulation and SOS tabs
// start their workers then.
const BubbleChart = dynamic(() => import("../../../components/Figures/Bubble"), {
  ssr: false,
  loading: TabLoading,
});
const MatchSection = dynamic(() => import("./matches"), { ssr: false, loading: TabLoading });
const AlliancesSection = dynamic(() => import("./alliances"), {
  ssr: false,
  loading: TabLoading,
});
const FiguresSection = dynamic(() => import("./figures"), { ssr: false, loading: TabLoading });
const SimulationSection = dynamic(() => import("./simulation"), {
  ssr: false,
  loading: TabLoading,
});
const SosSection = dynamic(() => import("./sos"), { ssr: false, loading: TabLoading });

// Today's date at the event; UTC when the file has no time zone.
function eventToday(timezone: string | null | undefined, now: Date): string {
  if (timezone) {
    try {
      return localDate(now, timezone);
    } catch (err) {
      // fall through
    }
  }
  return now.toISOString().slice(0, 10);
}

const Tabs = ({ eventId, year, data }: { eventId: string; year: number; data: EventData }) => {
  const router = useRouter();

  const MemoizedInsightsTable = useMemo(
    () => <InsightsTable eventId={eventId} data={data} />,
    [eventId, data]
  );

  const MemoizedBreakdownTable = useMemo(
    () =>
      BREAKDOWN_YEARS.includes(year) && (
        <div className="w-full flex flex-col justify-center items-center">
          <BreakdownTable
            year={year}
            yearData={data.year}
            data={data.team_events}
            csvFilename={`${data.event.key}_epa_breakdown.csv`}
            help={<HelpButton panel="event.breakdown" />}
            rowsPerPage={EVENT_ROWS_PER_PAGE}
          />
        </div>
      ),
    [year, data]
  );

  const MemoizedBubbleChart = useMemo(
    () => (
      <>
        <BubbleChart
          year={year}
          data={data.team_events}
          defaultFilters={{}}
          filters={{}}
          setFilters={() => {}}
          columnOptions={
            [
              "Total EPA",
              year >= CURR_YEAR && "Unitless EPA",
              year >= 2016 && "Auto",
              year >= 2016 && "Teleop",
              year >= 2016 && "Endgame",
              year >= 2016 && "Auto + Endgame",
              year >= 2016 && `${RP_NAMES[year][0]}`,
              year >= 2016 && `${RP_NAMES[year][1]}`,
              "Rank",
              "RPs / Match",
            ].filter(Boolean) as string[]
          }
        />
      </>
    ),
    [data, year]
  );

  const MemoizedQualMatchSection = useMemo(
    () => <MatchSection year={year} quals={true} data={data} />,
    [data, year]
  );

  // The event file's alliance list; for a file written before the round, the team events'
  // playoff records when they name alliances.
  const alliances = useMemo(() => data?.alliances ?? legacyAlliances(data?.team_events), [data]);

  const MemoizedAlliancesSection = useMemo(
    () => <AlliancesSection year={year} eventId={eventId} data={data} alliances={alliances} />,
    [year, eventId, data, alliances]
  );

  const MemoizedPlayoffMatchSection = useMemo(
    () => <MatchSection year={year} quals={false} data={data} alliances={alliances} />,
    [data, year, alliances]
  );

  const MemoizedFigureSection = useMemo(
    () => <FiguresSection year={year} eventId={eventId} data={data} />,
    [year, eventId, data]
  );

  const MemoizedSimulationSection = useMemo(
    () => <SimulationSection eventId={eventId} data={data} />,
    [eventId, data]
  );

  const MemoizedSosSection = useMemo(
    () => <SosSection eventId={eventId} data={data} />,
    [eventId, data]
  );

  const qualsN = data?.matches?.filter((match) => !match.elim)?.length || 0;
  const playoffTabsShown = playoffTabs({
    matches: data?.matches ?? [],
    allianceCount: alliances?.list?.length ?? 0,
    today: eventToday(data?.event?.timezone, new Date()),
    endDate: data?.event?.end_date ?? "",
  });

  let tabs = [
    { title: "Insights", content: MemoizedInsightsTable },
    BREAKDOWN_YEARS.includes(year) && { title: "Breakdown", content: MemoizedBreakdownTable },
    { title: "Bubble Chart", content: MemoizedBubbleChart, panel: "event.bubble" as const },
    qualsN > 0 && { title: "Qual Matches", content: MemoizedQualMatchSection },
    playoffTabsShown.alliances && { title: "Alliances", content: MemoizedAlliancesSection },
    playoffTabsShown.playoffs && {
      title: "Playoff Matches",
      content: MemoizedPlayoffMatchSection,
      aliases: ["elim-matches"],
    },
    { title: "Figures", content: MemoizedFigureSection },
    year !== 2015 &&
      (qualsN > 0 || data?.event?.status === "Upcoming") && {
        title: "Simulation",
        content: MemoizedSimulationSection,
        panel: "event.simulation" as const,
      },
    year !== 2015 && qualsN > 0 && { title: "SOS", content: MemoizedSosSection },
  ].filter(Boolean);

  const mainEvent = divisionToMainEvent[eventId];
  const isDivision = mainEvent !== undefined;
  const allDivisions = mainEventToDivisions[mainEvent] || [];
  const currDivision = allDivisions?.filter((division) => division.key === eventId)?.[0] || {};
  const otherDivisions = allDivisions?.filter((division) => division.key !== eventId);

  return (
    <>
      {isDivision && (
        <div className="w-full flex items-center justify-center mb-4 text-sm">
          <p className="mr-2">Other Divisions:</p>
          <Select
            options={otherDivisions?.map((division) => ({
              value: division.key,
              label: division.name,
            }))}
            value={{
              value: currDivision.key,
              label: currDivision.name,
            }}
            onChange={(e) => router.push(`/event/${e.value}`)}
            className="w-40"
          />
        </div>
      )}
      <TabsSection loading={data === undefined} error={false} tabs={tabs} />
    </>
  );
};

export default Tabs;
