"use client";

import React, { useEffect, useMemo, useState } from "react";

import dynamic from "next/dynamic";

import { Fetched } from "../../api/core/fetched";
import { readTeamsList } from "../../api/header";
import DataStatus from "../../components/DataStatus";
import { ShortTeam } from "../../types/data";
import PageLayout from "../shared/layout";
import TabLoading from "../shared/tabLoading";
import TabsSection from "../shared/tabs";
import SingleYear from "./singleYear";

// The All Time tab's code loads when the tab is first opened.
const MultiYear = dynamic(() => import("./multiYear"), { ssr: false, loading: TabLoading });

const Tabs = () => {
  const [result, setResult] = useState<Fetched<ShortTeam[]> | null>(null);

  useEffect(() => {
    readTeamsList().then(setResult);
  }, []);

  const teams = result?.status === "ok" ? result.data : null;
  const MemoizedSingleYear = useMemo(() => teams && <SingleYear teams={teams} />, [teams]);
  const MemoizedMultiYear = useMemo(() => teams && <MultiYear teams={teams} />, [teams]);

  let tabs = [
    { title: "This Year", content: MemoizedSingleYear, panel: "compare.this_year" as const },
    { title: "All Time", content: MemoizedMultiYear, panel: "compare.all_time" as const },
  ].filter((tab) => tab.title !== "");

  // teams/all that cannot be read: the status line, not an empty team list (F6.1).
  return (
    <PageLayout title="Compare Teams">
      {result?.status === "missing" ? (
        <DataStatus result={result} />
      ) : (
        <TabsSection loading={teams === null} error={false} tabs={tabs} />
      )}
    </PageLayout>
  );
};

export default Tabs;
