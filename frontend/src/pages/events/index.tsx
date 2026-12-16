"use client";

import React, { useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { wantsTeamEvents } from "../../api/core/pageReads";
import { TeamEventsFile } from "../../api/core/teamEvents";
import { reportStatusLine } from "../../api/errorReports";
import { isLiveYearAt } from "../../api/core/freshness";
import { getTeamEvents, getYearEvents } from "../../api/events";
import { keptVisitorPlace, visitorPlace } from "../../api/home";
import { heldIndex } from "../../api/storage";
import DataStatus from "../../components/DataStatus";
import { validateFilters } from "../../components/filter";
import { CURR_YEAR } from "../../constants";
import { useFollow } from "../../home/useFollow";
import SiteLayout from "../../layouts/siteLayout";
import { AppContext } from "../../pagesContent/context";
import { isBeingPlayed, localDate } from "../../dates/beingPlayed";
import {
  OrderInputs,
  orderInputsWhenReady,
  trailingOngoing,
  trailingStep,
} from "../../pagesContent/events/order";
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
  const readsTeamEvents = followReady && wantsTeamEvents(year, CURR_YEAR, follow.teams.length > 0);
  const [teamEvents, setTeamEvents] = useState<Fetched<TeamEventsFile> | null>(null);
  useEffect(() => {
    if (!readsTeamEvents) return;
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
  }, [readsTeamEvents]);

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

  const currAnswered = !!eventDataDict[CURR_YEAR] || !!missingByYear[CURR_YEAR];

  // Leftover 5.2: the trailing season's events being played join the current season's
  // Ongoing group. Once the season's events file has answered, before the trailing close
  // instant, the page looks at the index the reader holds then (`trailingStep`: never a
  // request of its own, so the first draw waits for no extra round trip); only while one
  // of its `trailing_windows` holds now does it read the trailing season's event list
  // (R5.3), and the cards wait for that. A read that fails, or an index without the
  // field, is the page's status line, reported; there is no reduced view. With no index
  // held (the events file came from the store with no request) the page is drawn as
  // built, with no previous-season event.
  const [trailing, setTrailing] = useState<Fetched<EventsData> | "none" | null>(null);
  const decideTrailing = year === CURR_YEAR && trailing === null && currAnswered;
  useEffect(() => {
    if (!decideTrailing) return;
    if (!isLiveYearAt(CURR_YEAR - 1, CURR_YEAR, Date.now())) {
      setTrailing("none");
      return;
    }
    const step = trailingStep(heldIndex(), Date.now());
    if (step.kind === "missing") {
      setTrailing(step.result);
      return;
    }
    if (step.kind !== "read") {
      setTrailing("none");
      return;
    }
    let alive = true;
    getYearEvents(CURR_YEAR - 1).then((result) => {
      if (alive) setTrailing(result);
    });
    return () => {
      alive = false;
    };
  }, [decideTrailing]);
  const trailingFailed = trailing !== null && trailing !== "none" && trailing.status !== "ok" ? trailing : null;

  const [order, setOrder] = useState<OrderInputs | null>(null);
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
  // The trailing season's events being played join them, by the same order.
  const trailingEvents = useMemo(
    () =>
      trailing !== null && trailing !== "none" && trailing.status === "ok"
        ? trailingOngoing(trailing.data.events, new Date(), { isBeingPlayed, localDate })
        : [],
    [trailing]
  );
  const ready = year !== CURR_YEAR || (order !== null && trailing !== null);
  const shown = useMemo(
    () =>
      !ready || data === undefined || year !== CURR_YEAR || trailingEvents.length === 0
        ? ready
          ? data
          : undefined
        : { ...data, events: [...data.events, ...trailingEvents] },
    [ready, data, year, trailingEvents]
  );

  return (
    <PageLayout title="Events" year={year} setYear={setYear}>
      {missing || (year === CURR_YEAR && trailingFailed) ? (
        <DataStatus result={missing ?? trailingFailed} />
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
