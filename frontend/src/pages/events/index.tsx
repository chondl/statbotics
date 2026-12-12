"use client";

import React, { useCallback, useContext, useEffect, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { getYearEvents } from "../../api/events";
import DataStatus from "../../components/DataStatus";
import { validateFilters } from "../../components/filter";
import SiteLayout from "../../layouts/siteLayout";
import { AppContext } from "../../pagesContent/context";
import Tabs from "../../pagesContent/events/tabs";
import PageLayout from "../../pagesContent/shared/layout";
import { EventsData } from "../../types/data";

const InnerPage = () => {
  const { eventDataDict, setEventDataDict, year, setYear } = useContext(AppContext);
  const data: EventsData | undefined = eventDataDict[year];
  // Failed reads by the season they were read for: a read that answers after the page has
  // moved to another season never shows there.
  const [missingByYear, setMissingByYear] = useState<ByKey<Fetched<EventsData>>>({});
  const missing = resultAt(missingByYear, String(year));

  const router = useRouter();
  const { year: queryYear, week, country, state, district, search } = router.query;

  useEffect(() => {
    document.title = "Events - Statbotics";
  }, []);

  const getFilters = useCallback(() => {
    const filters = {
      year: queryYear,
      week,
      country,
      state,
      district,
      search,
    };

    return validateFilters(
      filters,
      ["year", "week", "country", "state", "district", "search"],
      [undefined, "", "", "", "", ""]
    );
  }, [queryYear, week, country, state, district, search]);

  const [filters, setFilters] = useState(getFilters);

  useEffect(() => {
    if (queryYear) {
      const filterYear = parseInt(queryYear as string);
      if (filterYear !== year) setYear(filterYear);
    }

    setFilters(getFilters());
  }, [queryYear, year, setYear, getFilters]);

  // The season the address names, once known: no read starts for the default season
  // while the query may still name another.
  const queryYearNum = queryYear ? parseInt(queryYear as string) : NaN;
  const yearKnown =
    router.isReady && (!Number.isFinite(queryYearNum) || queryYearNum === year);
  useEffect(() => {
    const getDataForYear = async (year: number) => {
      if (!yearKnown || eventDataDict[year] || missingByYear[year]) {
        return;
      }

      const result = await getYearEvents(year);

      if (result.status !== "ok") {
        setMissingByYear((prev) => withResult(prev, String(year), result));
      } else {
        setEventDataDict((prev) => ({ ...prev, [year]: result.data }));
      }
    };

    getDataForYear(year);
  }, [yearKnown, eventDataDict, setEventDataDict, year, missingByYear]);

  return (
    <PageLayout title="Events" year={year} setYear={setYear}>
      {missing ? (
        <DataStatus result={missing} />
      ) : (
        <Tabs data={data} error={false} filters={filters} setFilters={setFilters} />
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
