"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";

import { Failure, RETRY_FAILED_MS, withoutKey } from "../../api/core/failedReads";
import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { lastSeasonOf, teamPageReadable } from "../../api/core/pageReads";
import { getTeam, getTeamYear } from "../../api/team";
import { readTeamFiguresWhenDrawn } from "../../api/teamFigures";
import ContentDrawn from "../../components/ContentDrawn";
import DataStatus from "../../components/DataStatus";
import { FollowButton } from "../../components/FollowButton";
import { QuickLinks, teamLinks } from "../../components/QuickLinks";
import { TeamIcon } from "../../components/TeamIcon";
import { CURR_YEAR } from "../../constants";
import { TeamData, TeamYearData } from "../../types/data";
import { formatTeamNumber } from "../../utils";
import PageLayout from "../shared/layout";
import NotFound from "../shared/notFound";
import { homeLine, neverPlayed, neverPlayedLine } from "./neverPlayed";
import SummaryTabs from "./summaryTabs";
import Tabs from "./tabs";

const PageContent = ({ team, paramYear }: { team: number; paramYear: number }) => {
  const [prevYear, _setPrevYear] = useState(paramYear);
  const [year, _setYear] = useState(paramYear);

  // Reads by the team and season they were read for ("254/2026"): a read that answers
  // after the page has moved to another team or season never shows there. A failed read
  // is kept for RETRY_FAILED_MS, or until the visitor chooses the season again.
  const keyOf = useCallback((y: number) => `${team}/${y}`, [team]);
  const [dataByKey, setDataByKey] = useState<ByKey<TeamYearData>>({});
  const [missingByKey, setMissingByKey] = useState<ByKey<Failure<Fetched<TeamYearData>>>>({});

  const setYear = useCallback(
    (newYear: number) => {
      setMissingByKey((prev) => withoutKey(prev, keyOf(newYear)));
      _setPrevYear(year);
      _setYear(newYear);
    },
    [year, keyOf]
  );
  // team/{n} of a listed team that has not played a match (no season to show).
  const [neverPlayedTeam, setNeverPlayedTeam] = useState<{ team: number; data: TeamData } | null>(
    null
  );
  const shownTeam = useRef(team);
  shownTeam.current = team;
  // A team known to have no season to show (its team/{n} read and naming no other season):
  // its "Team not found" is the page's content, no longer told from loading.
  const [knownNotFound, setKnownNotFound] = useState<number | null>(null);

  useEffect(() => {
    const _getTeamYearDataForYear = async (team: number, year: number) => {
      const key = `${team}/${year}`;
      if (dataByKey[key] || missingByKey[key]) {
        return;
      }

      // A file that could not be read: the status line, read again after the interval
      // (dropping the failure runs this effect again).
      const fail = (result: Fetched<TeamYearData>) => {
        const failure = { result, at: Date.now() };
        setMissingByKey((prev) => withResult(prev, key, failure));
        window.setTimeout(
          () => setMissingByKey((prev) => (prev[key] === failure ? withoutKey(prev, key) : prev)),
          RETRY_FAILED_MS
        );
      };

      const result = await getTeamYear(team, year);
      if (result.status === "missing") {
        fail(result);
        return;
      }

      if (result.status === "not_found") {
        // No data for this year (e.g. before rookie year); redirect to most recent valid year.
        // team/{n} that cannot be read is a missing file, not an unknown team.
        const teamResult = await getTeam(team);
        if (teamResult.status === "missing") {
          fail(teamResult);
          return;
        }
        // The same step as an intent read's (core/pageReads.ts).
        const nextYear = lastSeasonOf(teamResult, year);
        if (shownTeam.current === team && nextYear) {
          setYear(nextYear);
        } else if (shownTeam.current === team) {
          setKnownNotFound(team);
        }
        // A listed team with no season yet: its page says it has not played.
        if (shownTeam.current === team && teamResult.status === "ok" && neverPlayed(teamResult)) {
          setNeverPlayedTeam({ team, data: teamResult.data });
        }
        return;
      }

      setDataByKey((prev) => withResult(prev, key, result.data));
    };

    if (teamPageReadable(team, year, CURR_YEAR)) {
      _getTeamYearDataForYear(team, year);
    }
  }, [team, year, dataByKey, missingByKey, setYear]);

  const teamYearData = resultAt(dataByKey, keyOf(year)) ?? undefined;
  const fallbackTeamYearData = resultAt(dataByKey, keyOf(prevYear)) ?? undefined;
  const missing = resultAt(missingByKey, keyOf(year))?.result ?? null;

  // The current season's data is drawn (this effect runs after the draw that shows it): the
  // team's team figures part is read once that draw is painted, on a click inside a visit as
  // on a first load, so it never competes with the page's own first reads.
  const currentShown = year === CURR_YEAR && !!teamYearData;
  useEffect(() => {
    if (currentShown) readTeamFiguresWhenDrawn(team, CURR_YEAR);
  }, [team, currentShown]);

  if (!missing && !teamYearData && !fallbackTeamYearData) {
    if (neverPlayedTeam?.team === team) {
      const listed = neverPlayedTeam.data.team;
      return (
        <PageLayout
          title={`Team ${formatTeamNumber(team)}`}
          titleExtra={<FollowButton kind="team" id={team} bare />}
        >
          <div className="w-full flex flex-col items-center gap-2 mb-4 px-2 text-center">
            <div className="text-2xl lg:text-3xl">{listed.name}</div>
            <div>{homeLine(listed)}</div>
            <div className="mt-4">{neverPlayedLine(formatTeamNumber(team))}</div>
          </div>
          <ContentDrawn />
        </PageLayout>
      );
    }
    // Shown while the team is read too; only a known answer is the page's content: a team
    // read and naming no season, or an address no read can answer (not a number, a season
    // outside the seasons), which reads nothing.
    const known = knownNotFound === team || !teamPageReadable(team, year, CURR_YEAR);
    return (
      <>
        {known && <ContentDrawn />}
        <NotFound type="Team" />
      </>
    );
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
  const teamName = Object.values(dataByKey).find((data) => data?.team_year?.team === team)
    ?.team_year?.name;

  return (
    <PageLayout
      title={`Team ${formatTeamNumber(team)}`}
      year={year}
      setYear={setYear}
      years={yearOptions}
      includeSummary
      titleExtra={<FollowButton kind="team" id={team} bare />}
    >
      <div className="w-full flex flex-wrap items-center justify-center mb-4 gap-4 px-2">
        {teamName && (
          <span className="flex">
            <TeamIcon
              team={team}
              year={year >= 2002 && year <= CURR_YEAR ? year : CURR_YEAR}
              size={40}
            />
          </span>
        )}
        <div className="text-2xl lg:text-3xl">{teamName}</div>
        <QuickLinks links={teamLinks(team, year)} />
      </div>
      {missing && !teamYearData ? (
        // The status line under the year menu, so the visitor can move to another season.
        <DataStatus result={missing} />
      ) : year >= 2002 && year <= CURR_YEAR ? (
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
