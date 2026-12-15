"use client";

import React, { FC } from "react";

import CaHalfNote from "../../components/CaHalfNote";
import HelpButton from "../../components/Help/HelpButton";
import TitleLine from "../../components/Help/TitleLine";
import { filterData } from "../../components/filter";
import { FilterBar } from "../../components/filterBar";
import { CURR_YEAR } from "../../constants";
import { isBeingPlayed, localDate } from "../../dates/beingPlayed";
import { HelpPanelKey } from "../../help/panels";
import { APIEvent } from "../../types/api";
import { EventsData } from "../../types/data";
import { GROUP_NAMES, GroupName, jumpList } from "./groups";
import { CardLabel, OrderInputs, orderEvents } from "./order";

const defaultFilters = {
  week: "",
  country: "",
  state: "",
  district: "",
  search: "",
};

// The id of an event group's heading, for the jump list.
export const groupHeadingId = (name: string) => `events-group-${name.toLowerCase()}`;

const scrollToGroup = (name: string) => {
  // Scroll without changing the URL hash: the tab row reads the hash.
  document.getElementById(groupHeadingId(name))?.scrollIntoView({ behavior: "smooth" });
};

const JumpList = ({ items }: { items: { name: GroupName; count: number }[] }) => (
  <div className="w-full flex flex-wrap justify-center gap-2 mb-4">
    {items.map(({ name, count }) => (
      <button
        key={name}
        className="min-h-[40px] px-4 rounded-full border border-gray-200 text-blue-500 hover:bg-blue-50 text-sm"
        onClick={() => scrollToGroup(name)}
      >
        {`${name} (${count})`}
      </button>
    ))}
  </div>
);

const EventsLayout = ({
  data,
  filters,
  setFilters,
  SectionComponent,
  showJumpList = false,
  panel,
  order = null,
}: {
  data: EventsData;
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
  // The first group shown carries the tab's help button at the end of its heading.
  SectionComponent: FC<{
    name: string;
    data: EventsData;
    help?: React.ReactNode;
    labels?: { [key: string]: CardLabel };
  }>;
  showJumpList?: boolean;
  panel: HelpPanelKey;
  // The Events order's inputs, fixed once per page load (the Summary tab); null gives the
  // base order (the Table tab sorts by its own columns).
  order?: OrderInputs | null;
}) => {
  const actualFilters = Object.keys(defaultFilters).reduce(
    (acc, key) => ({ ...acc, [key]: filters[key] || defaultFilters[key] }),
    {}
  );

  const search = actualFilters?.["search"] || "";

  const filteredData: APIEvent[] = filterData(data.events, actualFilters).filter(
    (event: APIEvent) =>
      event.key?.toLowerCase().includes(search.toLowerCase()) ||
      event.name?.toLowerCase().includes(search.toLowerCase())
  );

  const N = filteredData.length;

  // Ongoing: being played, by the event's dates in its own time zone (contract 5.3),
  // the same rule as the home page. The filters apply before the Events order.
  const { groups, labels } = orderEvents(filteredData, order, {
    year: data?.year?.year,
    currYear: CURR_YEAR,
    now: new Date(),
    rule: { isBeingPlayed, localDate },
  });
  const counts = {
    Ongoing: groups.Ongoing.length,
    Upcoming: groups.Upcoming.length,
    Completed: groups.Completed.length,
  };
  const jumpItems = showJumpList ? jumpList(counts) : [];
  const firstGroup = GROUP_NAMES.find((name) => counts[name] > 0);

  return (
    <div className="w-full h-full flex flex-col items-center">
      <div className="flex justify-center mb-4">
        <FilterBar
          defaultFilters={defaultFilters}
          filters={actualFilters}
          setFilters={setFilters}
        />
      </div>
      {jumpItems.length > 0 && <JumpList items={jumpItems} />}
      {GROUP_NAMES.map((name) => {
        if (counts[name] === 0) {
          return null;
        }
        return (
          <SectionComponent
            key={name}
            name={name}
            data={{ year: data.year, events: groups[name] }}
            help={name === firstGroup ? <HelpButton panel={panel} /> : undefined}
            labels={labels}
          />
        );
      })}
      {N === 0 && <TitleLine title="" panel={panel} />}
      {N === 0 && (
        <div className="w-full h-full flex justify-center items-center">
          <div>No Events Found</div>
        </div>
      )}
      <CaHalfNote district={actualFilters["district"]} year={data?.year?.year} />
      <div className="h-4" />
    </div>
  );
};

export default EventsLayout;
