"use client";

import React, { useCallback, useEffect, useState } from "react";

import Image from "next/image";
import Link from "next/link";

import { Fetched } from "../../api/core/fetched";
import { getTeam, getTeamYear } from "../../api/team";
import DataStatus from "../../components/DataStatus";
import { TeamIcon } from "../../components/TeamIcon";
import { CURR_YEAR } from "../../constants";
import { TeamYearData } from "../../types/data";
import { formatTeamNumber } from "../../utils";
import PageLayout from "../shared/layout";
import NotFound from "../shared/notFound";
import SummaryTabs from "./summaryTabs";
import Tabs from "./tabs";

const PageContent = ({ team, paramYear }: { team: number; paramYear: number }) => {
  const [prevYear, _setPrevYear] = useState(paramYear);
  const [year, _setYear] = useState(paramYear);

  const setYear = useCallback(
    (newYear: number) => {
      _setPrevYear(year);
      _setYear(newYear);
    },
    [year]
  );

  const [teamYearDataDict, setTeamYearDataDict] = useState<{
    [key: number]: TeamYearData | undefined;
  }>({});

  const [missing, setMissing] = useState<Fetched<TeamYearData> | null>(null);

  useEffect(() => {
    setTeamYearDataDict({});
    setMissing(null);
  }, [team]);

  useEffect(() => {
    setMissing(null);
  }, [year]);

  useEffect(() => {
    const _getTeamYearDataForYear = async (team: number, year: number) => {
      if (teamYearDataDict[year]) {
        return;
      }

      const result = await getTeamYear(team, year);
      if (result.status === "missing") {
        setMissing(result);
        return;
      }

      if (result.status === "not_found") {
        // No data for this year (e.g. before rookie year); redirect to most recent valid year
        const teamResult = await getTeam(team);
        const years = teamResult.status === "ok" ? teamResult.data.team_years : [];
        const lastActiveYear = years.length ? Math.max(...years.map((ty) => ty.year)) : null;
        if (lastActiveYear && year !== lastActiveYear) {
          setYear(lastActiveYear);
        }
        return;
      }

      setTeamYearDataDict((prev) => ({ ...prev, [year]: result.data }));
    };

    if (!isNaN(team) && year >= 2002 && year <= CURR_YEAR) {
      _getTeamYearDataForYear(team, year);
    }
  }, [team, year, teamYearDataDict, setYear]);

  const teamYearData = teamYearDataDict?.[year];
  const fallbackTeamYearData = teamYearDataDict?.[prevYear];

  if (missing && !teamYearData) {
    return <DataStatus result={missing} />;
  }

  if (!teamYearData && !fallbackTeamYearData) {
    return <NotFound type="Team" />;
  }

  const effectiveData = teamYearData ?? fallbackTeamYearData;
  const rookieYear = effectiveData?.team?.rookie_year ?? 2002;
  const lastActiveYear = effectiveData?.team?.last_active_year;
  const lastYear = lastActiveYear ? Math.min(lastActiveYear, CURR_YEAR) : CURR_YEAR;

  const yearOptions = Array.from(
    { length: lastYear - rookieYear + 1 },
    (_, i) => rookieYear + i
  ).reverse();

  // remembers name when selecting a year without data
  const teamName = Object.values(teamYearDataDict).find((data) => data?.team_year?.team === team)
    ?.team_year?.name;

  return (
    <PageLayout
      title={`Team ${formatTeamNumber(team)}`}
      year={year}
      setYear={setYear}
      years={yearOptions}
      includeSummary
    >
      <div className="w-full flex items-center justify-center mb-4">
        {teamName && (
          <span className="mr-3 flex">
            <TeamIcon team={team} year={year >= 2002 && year <= CURR_YEAR ? year : CURR_YEAR}
              size={40}
            />
          </span>
        )}
        <div className="text-2xl lg:text-3xl">{teamName}</div>
        <Link
          href={`https://www.thebluealliance.com/team/${formatTeamNumber(team)}`}
          rel="noopener noreferrer"
          target="_blank"
          className="ml-4"
        >
          <Image src="/tba.png" alt="TBA" width={28} height={28} />
        </Link>
      </div>
      {year >= 2002 && year <= CURR_YEAR ? (
        <Tabs
          teamNum={team}
          year={year}
          teamYearData={teamYearData}
          fallbackTeamYearData={fallbackTeamYearData}
        />
      ) : (
        <SummaryTabs team={team} />
      )}
    </PageLayout>
  );
};

export default PageContent;
