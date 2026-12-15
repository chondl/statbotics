"use client";

import React, { useMemo } from "react";

import dynamic from "next/dynamic";

import { APITeam } from "../../types/api";
import { TeamYearData } from "../../types/data";
import TabLoading from "../shared/tabLoading";
import TabsSection from "../shared/tabs";
import OverviewSection from "./overview";

// The Figures tab's chart code loads when the tab is first opened.
const FigureSection = dynamic(() => import("./figures"), { ssr: false, loading: TabLoading });

const Tabs = ({
  teamNum,
  year,
  teamYearData,
  fallbackTeamYearData,
}: {
  teamNum: number;
  year: number;
  teamYearData: TeamYearData | undefined;
  fallbackTeamYearData: TeamYearData | undefined;
}) => {
  const matches = teamYearData?.matches || [];
  const numCompletedMatches = matches.filter((match) => match.status === "Completed").length;

  const MemoizedOverviewSection = useMemo(
    () => <OverviewSection teamYearData={teamYearData} />,
    [teamYearData]
  );

  const MemoizedFigureSection = useMemo(() => {
    // creates smooth transition
    const teamYear = teamYearData?.team_year ?? fallbackTeamYearData?.team_year;
    const matches = teamYearData?.team_matches ?? fallbackTeamYearData?.team_matches ?? [];
    return <FigureSection teamNum={teamNum} year={year} teamYear={teamYear} matches={matches} />;
  }, [teamNum, year, teamYearData, fallbackTeamYearData]);

  const tabs = [
    { title: "Overview", content: MemoizedOverviewSection, panel: "team.overview" as const },
    numCompletedMatches > 0 && { title: "Figures", content: MemoizedFigureSection },
  ].filter(Boolean);

  // The tab row is always drawn, also for a season with no matches (Overview alone), so
  // nothing moves when the data arrives or the season changes (leftover 5.6).
  return <TabsSection loading={teamYearData === undefined} error={false} tabs={tabs} />;
};

export default Tabs;
