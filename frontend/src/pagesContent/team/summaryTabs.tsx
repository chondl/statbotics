"use client";

import React, { useEffect, useMemo, useState } from "react";

import { getTeam } from "../../api/team";
import DataStatus from "../../components/DataStatus";
import { APITeam } from "../../types/api";
import TabsSection from "../shared/tabs";
import SummaryOverviewSection from "./summaryOverview";
import { SummaryRow } from "./types";

const SummaryTabs = ({ team }: { team: number }) => {
  const [teamData, setTeamData] = useState<APITeam | undefined>();
  const [teamYearsData, setTeamYearsData] = useState<SummaryRow[] | undefined>();
  const [error, setError] = useState(false);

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

      const result = await getTeam(team);
      if (result.status !== "ok") {
        setError(true);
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

  if (error) {
    return <DataStatus result={{ status: "missing", path: `team/${team}` }} />;
  }

  return (
    <TabsSection
      loading={teamData === undefined || teamYearsData === undefined}
      error={false}
      tabs={tabs}
    />
  );
};

export default SummaryTabs;
