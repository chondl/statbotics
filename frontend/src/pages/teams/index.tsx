"use client";

import React, { useCallback, useContext, useEffect, useRef, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { Failure, RETRY_FAILED_MS, withoutKey } from "../../api/core/failedReads";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { getYearTeamYears } from "../../api/teams";
import DataStatus from "../../components/DataStatus";
import { validateFilters } from "../../components/filter";
import { CURR_YEAR } from "../../constants";
import SiteLayout from "../../layouts/siteLayout";
import { AppContext } from "../../pagesContent/context";
import PageLayout from "../../pagesContent/shared/layout";
import Tabs from "../../pagesContent/teams/tabs";
import { TeamYearsData } from "../../types/data";

const InnerPage = () => {
  const { teamYearDataDict, setTeamYearDataDict, year, setYear } = useContext(AppContext);
  const data: TeamYearsData | undefined = teamYearDataDict[year];
  // Failed reads by the season they were read for: a read that answers after the page has
  // moved to another season never shows there. A failure is kept for RETRY_FAILED_MS, or
  // until the visitor chooses the season again; then the season is read again.
  const [missingByYear, setMissingByYear] = useState<ByKey<Failure<Fetched<TeamYearsData>>>>({});
  const missing = resultAt(missingByYear, String(year))?.result ?? null;
  const chooseYear = useCallback(
    (y: number) => {
      setMissingByYear((prev) => withoutKey(prev, String(y)));
      setYear(y);
    },
    [setYear]
  );
  // Years whose full list is loaded, so the effect stops re-reading them.
  const fullYears = useRef<Set<number>>(new Set());

  const router = useRouter();
  const { year: queryYear, country, state, district } = router.query;

  useEffect(() => {
    document.title = "Teams - Statbotics";
  }, []);

  const getFilters = useCallback(() => {
    const filters = {
      year: queryYear,
      country,
      state,
      district,
      is_competing: year === CURR_YEAR ? "" : undefined,
    };

    return validateFilters(
      filters,
      ["year", "country", "state", "district"],
      [undefined, "", "", ""]
    );
  }, [queryYear, country, state, district, year]);

  const [filters, setFilters] = useState(getFilters);

  useEffect(() => {
    if (queryYear) {
      const filterYear = parseInt(queryYear as string);
      if (filterYear !== year) setYear(filterYear);
    }

    setFilters(getFilters());
  }, [queryYear, year, setYear, getFilters]);

  useEffect(() => {
    const getDataForYear = async (year: number) => {
      if (missingByYear[year] || fullYears.current.has(year)) {
        return;
      }
      const key = String(year);

      // The current season shows its top-100 file first, then the full list.
      // Other seasons have no top-100 file and read the full list at once.
      const haveTop = (teamYearDataDict[year]?.team_years?.length ?? 0) > 0;
      const full = year !== CURR_YEAR || haveTop;
      const result = await getYearTeamYears(year, full ? undefined : 100);

      if (result.status !== "ok") {
        const failure = { result, at: Date.now() };
        setMissingByYear((prev) => withResult(prev, key, failure));
        // Read again after the interval: drop the failure, which runs this effect again.
        window.setTimeout(
          () => setMissingByYear((prev) => (prev[key] === failure ? withoutKey(prev, key) : prev)),
          RETRY_FAILED_MS
        );
      } else {
        if (full) fullYears.current.add(year);
        setTeamYearDataDict((prev) => ({ ...prev, [year]: result.data }));
      }
    };

    getDataForYear(year);
  }, [teamYearDataDict, setTeamYearDataDict, year, missingByYear]);

  return (
    <PageLayout title="Teams" year={year} setYear={chooseYear}>
      {missing ? (
        <DataStatus result={missing} />
      ) : (
        <Tabs year={year} data={data} error={false} filters={filters} setFilters={setFilters} />
      )}
    </PageLayout>
  );
};

const Page = () => {
  return (
    <SiteLayout>
      <InnerPage />
    </SiteLayout>
  );
};

export default Page;
