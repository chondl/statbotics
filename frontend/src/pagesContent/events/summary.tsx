"use client";

import React, { useState } from "react";

import Link from "next/link";

import { APIEvent } from "../../types/api";
import { EventsData } from "../../types/data";
import { formatEventName } from "../../utils";
import {
  GroupName,
  eventStatusText,
  hasShowAll,
  showAllLabel,
  showingLine,
  shownEvents,
} from "./groups";
import { CardLabel, OrderInputs } from "./order";
import EventsLayout, { groupHeadingId } from "./shared";

const EventCard = ({ event, label }: { event: APIEvent; label?: CardLabel }) => {
  const formatDates = (start: Date, end: Date) => {
    const startMonth = start.toUTCString().split(" ")[2];
    const endMonth = end.toUTCString().split(" ")[2];
    const startDate = start.getUTCDate();
    const endDate = end.getUTCDate();
    if (startMonth === endMonth && startDate === endDate) {
      return `${startMonth} ${startDate}`;
    }
    return `${startMonth} ${startDate} to ${endMonth} ${endDate}`;
  };

  const weekStr = event.week === 9 ? "Offseason" : `Week ${event.week}`;

  return (
    <Link href={`/event/${event.key}`}>
      <div className="h-auto md:h-40 m-2 p-4 rounded flex flex-col border-[1px] shadow hover:bg-blue-100 cursor-pointer">
        <div className="w-full flex-grow text-lg font-bold">{formatEventName(event.name, 45)}</div>
        {/* The Events order's label sits in a line every card has, so a labelled card is as
            tall as one without (R3.7). */}
        <div className="w-full h-4 text-xs leading-4 font-semibold text-blue-700" data-card-label>
          {label ?? ""}
        </div>
        <div className="w-full mb-2">
          {weekStr}, {formatDates(new Date(event.start_date), new Date(event.end_date))}
        </div>
        {event.status === "Ongoing" && <div className="w-full">{eventStatusText(event)}</div>}
      </div>
    </Link>
  );
};

const ShowAllButton = ({
  count,
  expanded,
  onClick,
}: {
  count: number;
  expanded: boolean;
  onClick: () => void;
}) => (
  <button
    className="px-4 min-h-[40px] rounded bg-blue-500 hover:bg-blue-600 text-white text-sm"
    onClick={onClick}
  >
    {showAllLabel(count, expanded)}
  </button>
);

// One event group: up to 50 cards, "Show all N" beside the heading and again after
// the last card shown. Each group opens and closes on its own.
const SummarySection = ({
  name,
  data,
  help,
  labels,
}: {
  name: string;
  data: EventsData;
  help?: React.ReactNode;
  labels?: { [key: string]: CardLabel };
}) => {
  const [expanded, setExpanded] = useState(false);
  const events = data?.events || [];
  const count = events.length;
  const cut = hasShowAll(count);
  const shown = shownEvents(events, expanded || !cut);

  const collapseFromBottom = () => {
    setExpanded(false);
    document.getElementById(groupHeadingId(name))?.scrollIntoView();
  };

  return (
    <div className="w-full">
      <div id={groupHeadingId(name)} className="w-full flex mt-4 mb-4 items-center scroll-mt-4">
        <div className="text-xl md:text-2xl font-bold">{`${name} Events (${count})`}</div>
        {cut && (
          <div className="ml-4">
            <ShowAllButton
              count={count}
              expanded={expanded}
              onClick={() => setExpanded(!expanded)}
            />
          </div>
        )}
        {help && <div className="ml-auto">{help}</div>}
      </div>
      <div className="w-full flex flex-wrap justify-center items-center mb-4">
        {shown.map((event) => (
          <div key={event.key} className="w-full md:w-1/2 lg:w-1/4">
            <EventCard event={event} label={labels?.[event.key]} />
          </div>
        ))}
      </div>
      {cut && (
        <div className="w-full flex flex-wrap justify-center items-center gap-4 mb-4">
          {!expanded && (
            <div className="text-sm text-gray-500">{showingLine(count, name as GroupName)}</div>
          )}
          <ShowAllButton
            count={count}
            expanded={expanded}
            onClick={expanded ? collapseFromBottom : () => setExpanded(true)}
          />
        </div>
      )}
    </div>
  );
};

const Summary = ({
  data,
  filters,
  setFilters,
  order,
}: {
  data: EventsData;
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
  order: OrderInputs | null;
}) => {
  return (
    <EventsLayout
      data={data}
      filters={filters}
      setFilters={setFilters}
      SectionComponent={SummarySection}
      showJumpList
      panel="events.summary"
      order={order}
    />
  );
};

export default Summary;
