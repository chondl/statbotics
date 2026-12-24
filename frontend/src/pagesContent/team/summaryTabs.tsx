"use client";

import React, { useEffect, useMemo, useState } from "react";

import { Fetched } from "../../api/core/fetched";
import { getTeamWithFigures } from "../../api/teamFigures";
import ContentDrawn from "../../components/ContentDrawn";
import DataStatus from "../../components/DataStatus";
import { APITeam } from "../../types/api";
import TabsSection from "../shared/tabs";
import SummaryOverviewSection from "./summaryOverview";
import { SummaryRow } from "./types";

const SummaryTabs = ({ team }: { team: number }) => {
  const [teamData, setTeamData] = useState<APITeam | undefined>();
  const [teamYearsData, setTeamYearsData] = useState<SummaryRow[] | undefined>();
  // The failed read and its team: a failure belongs to the team it was read for, and its
  // status line is reported with the read's own path and status.
  const [failed, setFailed] = useState<{ team: number; result: Fetched<unknown> } | null>(null);
  const error = failed !== null && failed.team === team;

  useEffect(() => {
    const _getTeamDataForYear = async (team: number) => {
      if (teamData) {
        if (teamData.team == team) {
          return;
        } else {
          setTeamData(undefined);
          setTeamYearsData(undefined);
          return; // Will trigger useEffect again
        }
      }

      // The current season's row from the team's team figures part.
      const result = await getTeamWithFigures(team);
      if (result.status !== "ok") {
        setFailed({ team, result });
        return;
      }
      setTeamData(result.data.team);
      setTeamYearsData(result.data.team_years);
    };

    _getTeamDataForYear(team);
  }, [team, teamData]);

  const MemoizedSummaryOverviewSection = useMemo(
    () => <SummaryOverviewSection teamData={teamData} teamYearsData={teamYearsData} />,
    [teamData, teamYearsData]
  );

  const tabs = [{ title: "Overview", content: MemoizedSummaryOverviewSection }];

  if (error && failed) {
    // A not_found answer draws nothing more: the tab as it is is the content.
    return (
      <>
        {failed.result.status === "not_found" && <ContentDrawn />}
        <DataStatus result={failed.result} />
      </>
    );
  }

  return (
    <TabsSection
      loading={teamData === undefined || teamYearsData === undefined}
      error={false}
      tabs={tabs}
      hideLoneTab="always"
    />
  );
};

export default SummaryTabs;
