"use client";

import React, { useCallback, useMemo } from "react";

import dynamic from "next/dynamic";

import { BREAKDOWN_YEARS, CURR_YEAR, RP_NAMES } from "../../constants";
import { TeamYearsData, emptyTeamYearsData } from "../../types/data";
import TabLoading from "../shared/tabLoading";
import TabsSection from "../shared/tabs";
import { tabSlug } from "../shared/tabsLogic";
import InsightsTable from "./insightsTable";
import { TeamsAction } from "./teamsSource";

// The later tabs' code loads when the tab is first opened.
const BreakdownTable = dynamic(() => import("./breakdownTable"), {
  ssr: false,
  loading: TabLoading,
});
const BubbleChart = dynamic(() => import("../../components/Figures/Bubble"), {
  ssr: false,
  loading: TabLoading,
});
const FigureSection = dynamic(() => import("./figures"), { ssr: false, loading: TabLoading });

// `top`: `data` is the season's top-100 file, not the full season. The Insights tab draws
// it; the other tabs wait for the full season, which opening them asks for (`onAction`).
const Tabs = ({
  year,
  data,
  top,
  error,
  filters,
  setFilters,
  onAction,
}: {
  year: number;
  data: TeamYearsData | undefined;
  top: boolean;
  error: boolean;
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
  onAction: (action: TeamsAction) => void;
}) => {
  // More rows exist beyond the top 100 drawn.
  const morePages = top && (data?.team_years?.length ?? 0) >= 100;

  const MemoizedInsightsTable = useMemo(
    () => (
      <InsightsTable
        year={year}
        data={data || emptyTeamYearsData}
        filters={filters}
        setFilters={(newFilters) => setFilters({ ...filters, ...newFilters })}
        morePages={morePages}
        onAction={top ? onAction : undefined}
      />
    ),
    [year, data, filters, setFilters, morePages, top, onAction]
  );

  const MemoizedBreakdownTable = useMemo(
    () =>
      BREAKDOWN_YEARS.includes(year) &&
      (top ? (
        <TabLoading />
      ) : (
        <BreakdownTable
          year={year}
          data={data || emptyTeamYearsData}
          filters={filters}
          setFilters={(newFilters) => setFilters({ ...filters, ...newFilters })}
        />
      )),
    [year, data, top, filters, setFilters]
  );

  const MemoizedBubbleChart = useMemo(
    () =>
      top ? (
        <TabLoading />
      ) : (
        <BubbleChart
          year={year}
          data={data?.team_years ?? []}
          defaultFilters={{ country: "", state: "", district: "" }}
          filters={filters}
          setFilters={(newFilters) => setFilters({ ...filters, ...newFilters })}
          columnOptions={
            [
              "Total EPA",
              year >= CURR_YEAR && "Unitless EPA",
              year >= 2016 && "Auto",
              year >= 2016 && "Teleop",
              year >= 2016 && "Endgame",
              year >= 2016 && "Auto + Endgame",
              RP_NAMES[year] && `${RP_NAMES[year][0]}`,
              RP_NAMES[year] && `${RP_NAMES[year][1]}`,
              "Wins",
              "Win Rate",
            ].filter(Boolean) as string[]
          }
        />
      ),
    [year, data, top, filters, setFilters]
  );

  const MemoizedFigureSection = useMemo(
    () => (top ? <TabLoading /> : <FigureSection year={year} data={data || emptyTeamYearsData} />),
    [year, data, top]
  );

  const tabs = [
    { title: "Insights", content: MemoizedInsightsTable },
    BREAKDOWN_YEARS.includes(year) && { title: "Breakdown", content: MemoizedBreakdownTable },
    { title: "Bubble Chart", content: MemoizedBubbleChart, panel: "teams.bubble" as const },
    { title: "Figures", content: MemoizedFigureSection },
  ].filter(Boolean);

  const onShow = useCallback((title: string) => onAction({ tab: tabSlug(title) }), [onAction]);

  return <TabsSection loading={data === undefined} error={error} tabs={tabs} onShow={onShow} />;
};

export default Tabs;
