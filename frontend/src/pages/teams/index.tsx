"use client";

import React, { useCallback, useContext, useEffect, useRef, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { Failure, RETRY_FAILED_MS, withoutKey } from "../../api/core/failedReads";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { paths } from "../../api/core/paths";
import { prefetchFile } from "../../api/storage";
import { getYearTeamYears } from "../../api/teams";
import DataStatus from "../../components/DataStatus";
import NoSeason, { NO_SEASON } from "../../components/NoSeason";
import { validateFilters } from "../../components/filter";
import { CURR_YEAR } from "../../constants";
import SiteLayout from "../../layouts/siteLayout";
import { AppContext } from "../../pagesContent/context";
import PageLayout from "../../pagesContent/shared/layout";
import Tabs from "../../pagesContent/teams/tabs";
import {
  TeamsAction,
  TeamsView,
  needsSeason,
  teamsSource,
} from "../../pagesContent/teams/teamsSource";
import { TeamYearsData } from "../../types/data";

// After the page's next idle moment (contract 4.4's rule for background work).
function whenIdle(work: () => void) {
  const w = window as any;
  if (typeof w.requestIdleCallback === "function") w.requestIdleCallback(work);
  else window.setTimeout(work, 0);
}

// Loads a season's full list into the browser's cache without inflating or parsing it.
function prefetchSeason(year: number) {
  try {
    prefetchFile(paths.yearTeamYears(year, undefined, CURR_YEAR)).catch(() => {});
  } catch {
    // A prefetch is only a head start: the read that needs the file makes its own request.
  }
}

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
  // Seasons whose full list is drawn, and seasons whose full list was prefetched.
  const [fullYears, setFullYears] = useState<Set<number>>(() => new Set());
  const prefetched = useRef<Set<number>>(new Set());

  const router = useRouter();
  const { year: queryYear, country, state, district } = router.query;

  // The address the visitor arrived at, once its query is known, and the first action
  // since that needs the full season (`teamsSource`).
  const [arrival, setArrival] = useState<TeamsView | null>(null);
  const [action, setAction] = useState<TeamsAction | null>(null);
  useEffect(() => {
    if (router.isReady && arrival === null) {
      setArrival({ query: { ...router.query }, hash: window.location.hash });
    }
  }, [router.isReady, router.query, arrival]);
  const source = arrival === null ? null : teamsSource(arrival, action);

  const onAction = useCallback((a: TeamsAction) => {
    if (needsSeason(a)) setAction((prev) => prev ?? a);
  }, []);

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

  const [filters, setFiltersState] = useState(getFilters);
  const setFilters = useCallback(
    (f: { [key: string]: any }) => {
      onAction("filter");
      setFiltersState(f);
    },
    [onAction]
  );

  useEffect(() => {
    if (queryYear) {
      const filterYear = parseInt(queryYear as string);
      if (filterYear !== year) setYear(filterYear);
    }

    setFiltersState(getFilters());
  }, [queryYear, year, setYear, getFilters]);

  // The season the address names, once known: no read starts for the default season
  // while the query may still name another, and none for the year without a season.
  const queryYearNum = queryYear ? parseInt(queryYear as string) : NaN;
  const yearKnown =
    source !== null &&
    year !== NO_SEASON &&
    (!Number.isFinite(queryYearNum) || queryYearNum === year);

  useEffect(() => {
    if (!yearKnown || source === null) return;
    const full = source === "full";
    if (missingByYear[year] || fullYears.has(year)) return;
    if (!full && teamYearDataDict[year]) return;
    const key = String(year);

    const getDataForYear = async () => {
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
        if (full) setFullYears((prev) => new Set(prev).add(year));
        setTeamYearDataDict((prev) => ({ ...prev, [year]: result.data }));
      }
    };

    getDataForYear();
  }, [yearKnown, source, teamYearDataDict, setTeamYearDataDict, year, missingByYear, fullYears]);

  // `top`: what is drawn for the season is its top-100 file (or nothing yet).
  // On the default view the full season's bytes are fetched once the page is idle, so an
  // action that needs them finds them in the browser's cache. Nothing inflates or parses
  // them until then.
  const top = !fullYears.has(year);
  useEffect(() => {
    if (source !== "top" || !top || data === undefined || prefetched.current.has(year)) return;
    prefetched.current.add(year);
    whenIdle(() => prefetchSeason(year));
  }, [source, top, data, year]);

  return (
    <PageLayout title="Teams" year={year} setYear={chooseYear}>
      {year === NO_SEASON ? (
        <NoSeason />
      ) : missing ? (
        <DataStatus result={missing} />
      ) : (
        <Tabs
          year={year}
          data={data}
          top={top}
          error={false}
          filters={filters}
          setFilters={setFilters}
          onAction={onAction}
        />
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
