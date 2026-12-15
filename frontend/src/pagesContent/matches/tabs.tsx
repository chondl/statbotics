"use client";

import React, { useMemo } from "react";

import TabsSection from "../shared/tabs";
import UpcomingMatches from "./upcoming";

// The Matches page holds the Upcoming list alone (R4.8a): no tab row, and the list's help
// button at the right of its first line. The list marks its own content drawn.
const Tabs = ({
  error,
  filters,
  setFilters,
}: {
  error: boolean;
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
}) => {
  const MemoizedUpcoming = useMemo(
    () => (
      <UpcomingMatches
        filters={filters}
        setFilters={(newFilters) => setFilters({ ...filters, ...newFilters })}
      />
    ),
    [filters, setFilters]
  );

  const tabs = [{ title: "Upcoming", content: MemoizedUpcoming, panel: "matches.upcoming" as const }];

  return <TabsSection loading={false} error={error} tabs={tabs} hideLoneTab contentInTabs />;
};

export default Tabs;
