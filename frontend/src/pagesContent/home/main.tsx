"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";

import Link from "next/link";

import { Fetched } from "../../api/core/fetched";
import { getHomeListing, getHomeLive, visitorPlace } from "../../api/home";
import ContentDrawn from "../../components/ContentDrawn";
import DataStatus from "../../components/DataStatus";
import { HelpOverride } from "../../components/Help/helpContext";
import StoredCopyNotice from "../../components/StoredCopyNotice";
import { CURR_YEAR } from "../../constants";
import { isBeingPlayed, isListed } from "../../dates/beingPlayed";
import {
  PageState,
  RowPlan,
  homeLive,
  isRowOpen,
  listedKeys,
  liveStatusLine,
  matchDue,
  pageState,
  planRows,
  readerDate,
  updatedLine,
  updatedStamps,
} from "../../home/homeLogic";
import { useFollow } from "../../home/useFollow";
import { HomeListing, HomeLive } from "../../types/home";
import { Contain } from "./contain";
import { EventList } from "./eventList";
import { NothingListed } from "./nothingListed";
import { HeadLine, Intro, StatusLineOf } from "./parts";
import { Preseason } from "./preseason";

// How often an open home page re-reads its two files. Each re-read is a conditional
// request (`cache: "no-cache"`), so a file that has not changed downloads nothing.
const REREAD_MS = 60 * 1000;

// Keep the last good copy when a re-read fails.
function keepGood<T>(prev: Fetched<T> | null, next: Fetched<T>): Fetched<T> {
  return next.status !== "ok" && prev?.status === "ok" ? prev : next;
}

export default function HomeMain() {
  const [listing, setListing] = useState<Fetched<HomeListing> | null>(null);
  const [live, setLive] = useState<Fetched<HomeLive> | null>(null);
  const [now, setNow] = useState<Date | null>(null);
  const [place, setPlace] = useState<{ lat: number; lon: number } | null | undefined>(undefined);
  const { follow, ready } = useFollow();
  const plan = useRef<RowPlan | null>(null);

  useEffect(() => {
    let alive = true;
    const read = async () => {
      const [l, v] = await Promise.all([getHomeListing(), getHomeLive()]);
      if (!alive) return;
      setListing((prev) => keepGood(prev, l));
      setLive((prev) => keepGood(prev, v));
      setNow(new Date());
    };
    read();
    const timer = window.setInterval(read, REREAD_MS);
    visitorPlace().then((p) => alive && setPlace(p));
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, []);

  const L = listing?.status === "ok" ? listing.data : null;
  const liveState = homeLive(listing, live);
  const V = liveState.data;
  // The live file its status lines stand for, as they are reported.
  const liveLine: StatusLineOf | null = liveStatusLine(live, liveState.failed);
  const today = now ? readerDate(now) : null;

  const keys = useMemo(
    () => (L && now ? listedKeys(L, now, CURR_YEAR, isListed) : []),
    [L, now]
  );

  const state: PageState | null =
    L && today
      ? pageState({
          firstStartDate: L.preseason?.first_start_date ?? null,
          today,
          listedCount: keys.length,
          nextCount: L.next.filter((k) => L.events[k]).length,
        })
      : null;

  // Which rows start open, and the order: worked out once, when the follows and the
  // visitor's place are known, so rows do not move while the reader looks at them.
  if (!plan.current && L && now && ready && place !== undefined && live && state === "listed") {
    plan.current = planRows({
      keys,
      events: L.events,
      followEvents: follow.events,
      followTeams: follow.teams,
      place,
      now,
      isBeingPlayed,
    });
  }

  const order = useMemo(() => {
    if (!plan.current || !L) return [];
    const known = plan.current.order.filter((k) => keys.includes(k));
    const added = keys
      .filter((k) => !plan.current.order.includes(k))
      .sort((a, b) => (L.events[a].name < L.events[b].name ? -1 : 1));
    return known.concat(added);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [keys, L, plan.current]);

  // Changes with each new copy of either file.
  const dataKey = `${L?.changed_at ?? ""}|${V?.changed_at ?? ""}|${V?.checked_at ?? ""}`;

  const nowS = now ? now.getTime() / 1000 : 0;
  const updated =
    L && now
      ? updatedLine({
          ...updatedStamps(state, L, liveState),
          nowSeconds: nowS,
          due: matchDue(V, keys, nowS),
          active: state === "listed" && keys.some((k) => isBeingPlayed(L.events[k], now)),
        })
      : null;

  let body: React.ReactNode = null;
  let title = "";
  if (listing && listing.status !== "ok") {
    body = <DataStatus result={listing} />;
  } else if (L && state === "preseason" && L.preseason) {
    title = `The ${L.year} season`;
    const names: { [t: number]: string } = {};
    L.preseason.top_projected.forEach((t) => (names[t.team] = t.name));
    L.preseason.last_top.forEach((t) => (names[t.team] = t.name));
    body = <Preseason year={L.year} pre={L.preseason} today={today} teamNames={names} />;
  } else if (L && state === "listed") {
    title = `Events this week (${keys.length})`;
    body = plan.current ? (
      <EventList
        order={order}
        isOpen={(k) => isRowOpen(k, plan.current, follow.rows)}
        events={L.events}
        live={V?.events ?? {}}
        year={L.year}
        now={now}
        today={today}
        followTeams={follow.teams}
        dataKey={dataKey}
        liveFailed={liveState.failed}
        liveLine={liveLine}
      />
    ) : null;
  } else if (L && state === "nothing") {
    title = "No events running";
    const first = L.preseason?.first_start_date ?? null;
    body = (
      <NothingListed
        listing={L}
        live={V?.events ?? {}}
        today={today}
        followTeams={follow.teams}
        normalized={!!first && today < first}
        liveFailed={liveState.failed}
        liveLine={liveLine}
      />
    );
  } else if (L && state === "season_over") {
    title = `The ${L.year} season`;
    body = (
      <div className="text-gray-700">
        No more {L.year} events are scheduled.{" "}
        <Link href={`/events?year=${L.year}`} className="text-blue-600">
          {L.year} events
        </Link>
      </div>
    );
  }

  return (
    <HelpOverride.Provider value={{ year: L?.year ?? CURR_YEAR, beforeWeek1: state === "preseason" }}>
      <div className="w-full max-w-[1280px] mx-auto flex-grow p-3 md:p-4 text-gray-800">
        <Intro />
        {(title || L) && <HeadLine title={title} updated={updated} />}
        <StoredCopyNotice />
        {body !== null && <ContentDrawn />}
        <Contain resetKey={dataKey}>{body}</Contain>
      </div>
    </HelpOverride.Provider>
  );
}
