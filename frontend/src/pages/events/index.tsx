"use client";

import React, { useCallback, useContext, useEffect, useRef, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { TeamEventsFile } from "../../api/core/teamEvents";
import { reportStatusLine } from "../../api/errorReports";
import { getTeamEvents, getYearEvents } from "../../api/events";
import { keptVisitorPlace, visitorPlace } from "../../api/home";
import DataStatus from "../../components/DataStatus";
import { validateFilters } from "../../components/filter";
import { CURR_YEAR } from "../../constants";
import { useFollow } from "../../home/useFollow";
import SiteLayout from "../../layouts/siteLayout";
import { AppContext } from "../../pagesContent/context";
import { OrderInputs, orderInputsWhenReady } from "../../pagesContent/events/order";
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

  // The Events order (design section 3): the current season only, worked out once per page
  // load and never again when the place arrives later; a filter change re-applies the same
  // inputs.
  const { follow, ready: followReady } = useFollow();
  const wantsTeamEvents = followReady && follow.teams.length > 0 && year === CURR_YEAR;
  const [teamEvents, setTeamEvents] = useState<Fetched<TeamEventsFile> | null>(null);
  useEffect(() => {
    if (!wantsTeamEvents) return;
    let alive = true;
    getTeamEvents().then((result) => {
      if (!alive) return;
      // The design's degradation "team-events list unreadable": the page orders without
      // the followed-teams step, and the failure is reported as any failed read is.
      if (result.status === "missing") reportStatusLine(result.path, result.httpStatus ?? null);
      setTeamEvents(result);
    });
    return () => {
      alive = false;
    };
  }, [wantsTeamEvents]);

  // The reader's place: kept earlier in the visit, or looked up now (the first page of a
  // visit); used only if known when the page orders. The first draw never waits for it.
  const place = useRef<{ lat: number; lon: number } | null>(null);
  useEffect(() => {
    let alive = true;
    place.current = keptVisitorPlace();
    if (place.current === null) {
      visitorPlace().then((p) => {
        if (alive) place.current = p;
      });
    }
    return () => {
      alive = false;
    };
  }, []);

  const [order, setOrder] = useState<OrderInputs | null>(null);
  const currAnswered = !!eventDataDict[CURR_YEAR] || !!missingByYear[CURR_YEAR];
  useEffect(() => {
    if (order !== null || year !== CURR_YEAR) return;
    const inputs = orderInputsWhenReady({
      followReady,
      followTeams: follow.teams,
      followEvents: follow.events,
      eventsAnswered: currAnswered,
      teamEvents,
      place: place.current,
    });
    if (inputs !== null) setOrder(inputs);
  }, [order, year, followReady, follow, currAnswered, teamEvents]);

  // The current season's cards are drawn once the order is known, so nothing moves after
  // the first draw.
  const shown = year === CURR_YEAR && order === null ? undefined : data;

  return (
    <PageLayout title="Events" year={year} setYear={setYear}>
      {missing ? (
        <DataStatus result={missing} />
      ) : (
        <Tabs
          data={shown}
          error={false}
          filters={filters}
          setFilters={setFilters}
          order={year === CURR_YEAR ? order : null}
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
