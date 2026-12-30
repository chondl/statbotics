"use client";

import React, { useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { useRouter } from "next/router";

import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { FileRead, eventPlacesFile } from "../../api/core/pageReads";
import { EventPlacesFile, TeamEventsFile } from "../../api/core/teamEvents";
import { reportStatusLine } from "../../api/errorReports";
import { getOrderFile, getYearEvents } from "../../api/events";
import { keptVisitorPlace, visitorPlace } from "../../api/home";
import { readIndex } from "../../api/storage";
import DataStatus from "../../components/DataStatus";
import NoSeason, { NO_SEASON } from "../../components/NoSeason";
import { validateFilters } from "../../components/filter";
import { CURR_YEAR } from "../../constants";
import { useFollow } from "../../home/useFollow";
import SiteLayout from "../../layouts/siteLayout";
import { AppContext } from "../../pagesContent/context";
import { isBeingPlayed, localDate } from "../../dates/beingPlayed";
import {
  OrderInputs,
  OrderStart,
  orderReadsStart,
  orderStep,
  trailingOngoing,
  trailingStep,
  trailingWantsIndex,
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
  // while the query may still name another, and none for the year without a season.
  const queryYearNum = queryYear ? parseInt(queryYear as string) : NaN;
  const yearKnown =
    router.isReady &&
    year !== NO_SEASON &&
    (!Number.isFinite(queryYearNum) || queryYearNum === year);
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

  // The reader's place: kept earlier in the visit, or looked up now (the first page of a
  // visit); used only if known when the page orders. The first draw never waits for it.
  // Declared before the order's reads, which look at it when they start.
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

  // The Events order (design section 3), for every season: worked out once per load of a
  // season and never again when the place arrives later; a filter change re-applies the
  // same inputs. Each season's files and order are kept under the season they were read
  // for. The order's files start with the season's events file: each team's events for a
  // reader who follows a team, and another season's places file (from 2012) when the place
  // is known then (`eventsOrderFiles`).
  const { follow, ready: followReady } = useFollow();
  const key = String(year);
  // The follows each season's order uses, fixed when its reads start (R3.3): a follow made
  // in another tab mid-load takes effect at the next load.
  const [startedBy, setStartedBy] = useState<ByKey<OrderStart>>({});
  const [teamEventsBy, setTeamEventsBy] = useState<ByKey<Fetched<TeamEventsFile>>>({});
  const [placesAskedBy, setPlacesAskedBy] = useState<ByKey<true>>({});
  const [placesBy, setPlacesBy] = useState<ByKey<Fetched<EventPlacesFile>>>({});
  const [orderBy, setOrderBy] = useState<ByKey<OrderInputs>>({});
  const [orderMissingBy, setOrderMissingBy] = useState<ByKey<Fetched<unknown>>>({});

  const askPlaces = useCallback((season: number, f: FileRead) => {
    setPlacesAskedBy((prev) => withResult(prev, String(season), true as const));
    getOrderFile<EventPlacesFile>(f).then((result) =>
      setPlacesBy((prev) => withResult(prev, String(season), result))
    );
  }, []);

  useEffect(() => {
    if (!followReady || !yearKnown || resultAt(startedBy, key) !== null) return;
    const season = year;
    const { files, started } = orderReadsStart(season, CURR_YEAR, follow, place.current);
    setStartedBy((prev) => withResult(prev, String(season), started));
    if (files.teamEvents !== null) {
      getOrderFile<TeamEventsFile>(files.teamEvents).then((result) => {
        // The design's degradation "team-events list unreadable": the page orders without
        // the followed-teams step, and the failure is reported as any failed read is.
        if (result.status === "missing") reportStatusLine(result.path, result.httpStatus ?? null);
        setTeamEventsBy((prev) => withResult(prev, String(season), result));
      });
    }
    if (files.places !== null) askPlaces(season, files.places);
  }, [followReady, yearKnown, startedBy, key, year, follow, askPlaces]);

  const yearAnswered = !!eventDataDict[year] || !!missingByYear[year];
  const order = resultAt(orderBy, key);
  const orderMissing = resultAt(orderMissingBy, key);
  const teamEvents = resultAt(teamEventsBy, key);
  const placesAsked = resultAt(placesAskedBy, key) !== null;
  const places = resultAt(placesBy, key);
  const started = resultAt(startedBy, key);
  useEffect(() => {
    if (order !== null || orderMissing !== null || started === null) return;
    const season = year;
    const step = orderStep({
      year: season,
      currYear: CURR_YEAR,
      started,
      eventsAnswered: yearAnswered,
      teamEvents,
      placesAsked,
      places,
      place: place.current,
    });
    if (step.kind === "read-places") askPlaces(season, eventPlacesFile(season));
    else if (step.kind === "missing") setOrderMissingBy((prev) => withResult(prev, String(season), step.result));
    else if (step.kind === "order") setOrderBy((prev) => withResult(prev, String(season), step.inputs));
  }, [order, orderMissing, started, year, yearAnswered, teamEvents, placesAsked, places, askPlaces]);

  // Leftover 5.2: the trailing season's events being played join the current season's
  // Ongoing group. While the previous season can still be open (`trailingWantsIndex`), the
  // page reads the index (the one of the minute, else one request); only while one of its
  // `trailing_windows` holds now does it read the trailing season's event list (R5.3). The
  // cards wait for those answers. A read that fails, or an index without the field, is the
  // page's status line, reported; there is no reduced view. The rest of the year the page
  // reads nothing more and does not wait.
  const [trailing, setTrailing] = useState<Fetched<EventsData> | "none" | null>(null);
  const decideTrailing = year === CURR_YEAR && trailing === null;
  useEffect(() => {
    if (!decideTrailing) return;
    if (!trailingWantsIndex(Date.now(), CURR_YEAR)) {
      setTrailing("none");
      return;
    }
    let alive = true;
    readIndex().then((index) => {
      if (!alive) return;
      const step = trailingStep(index, Date.now());
      if (step.kind === "missing") setTrailing(step.result);
      else if (step.kind === "none") setTrailing("none");
      else
        getYearEvents(CURR_YEAR - 1).then((result) => {
          if (alive) setTrailing(result);
        });
    });
    return () => {
      alive = false;
    };
  }, [decideTrailing]);
  const trailingFailed = trailing !== null && trailing !== "none" && trailing.status !== "ok" ? trailing : null;

  // A season's cards are drawn once its order is known, so nothing moves after the first
  // draw. On the current season the trailing season's events being played join them, by
  // the same order.
  const trailingEvents = useMemo(
    () =>
      trailing !== null && trailing !== "none" && trailing.status === "ok"
        ? trailingOngoing(trailing.data.events, new Date(), { isBeingPlayed, localDate })
        : [],
    [trailing]
  );
  const ready = order !== null && (year !== CURR_YEAR || trailing !== null);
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
      {year === NO_SEASON ? (
        <NoSeason />
      ) : missing || (year === CURR_YEAR && trailingFailed) || orderMissing ? (
        // Another season's places file that cannot be read is the status line too: no
        // reduced order is decided for it.
        <DataStatus result={missing ?? (year === CURR_YEAR ? trailingFailed : null) ?? orderMissing} />
      ) : (
        <Tabs data={shown} error={false} filters={filters} setFilters={setFilters} order={order} />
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
