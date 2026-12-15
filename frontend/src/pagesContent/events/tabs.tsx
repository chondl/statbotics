"use client";

import React, { useMemo } from "react";

import TabsSection from "../../pagesContent/shared/tabs";
import { EventsData } from "../../types/data";
import Table from "./insightsTable";
import { OrderInputs } from "./order";
import Summary from "./summary";

const Tabs = ({
  data,
  error,
  filters,
  setFilters,
  order,
}: {
  data: EventsData;
  error: boolean;
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
  // The Summary tab's Events order (the Table tab sorts by its own columns).
  order: OrderInputs | null;
}) => {
  const MemoizedSummary = useMemo(
    () => (
      <Summary
        data={data}
        filters={filters}
        setFilters={(newFilters) => setFilters({ ...filters, ...newFilters })}
        order={order}
      />
    ),
    [data, filters, setFilters, order]
  );
  const MemoizedTable = useMemo(
    () => (
      <Table
        data={data}
        filters={filters}
        setFilters={(newFilters) => setFilters({ ...filters, ...newFilters })}
      />
    ),
    [data, filters, setFilters]
  );
  const tabs = [
    { title: "Summary", content: MemoizedSummary },
    { title: "Table", content: MemoizedTable },
  ];

  return <TabsSection loading={data === undefined} error={error} tabs={tabs} />;
};

export default Tabs;
