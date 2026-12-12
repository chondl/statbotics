"use client";

import React, { useEffect, useMemo, useState } from "react";

import dynamic from "next/dynamic";

import { getAllTeams } from "../../api/header";
import { ShortTeam } from "../../types/data";
import PageLayout from "../shared/layout";
import TabLoading from "../shared/tabLoading";
import TabsSection from "../shared/tabs";
import SingleYear from "./singleYear";

// The All Time tab's code loads when the tab is first opened.
const MultiYear = dynamic(() => import("./multiYear"), { ssr: false, loading: TabLoading });

const Tabs = () => {
  const [teams, setTeams] = useState<ShortTeam[]>([]);

  useEffect(() => {
    getAllTeams().then((data) => setTeams(data));
  }, []);

  const MemoizedSingleYear = useMemo(() => <SingleYear teams={teams} />, [teams]);
  const MemoizedMultiYear = useMemo(() => <MultiYear teams={teams} />, [teams]);

  let tabs = [
    { title: "This Year", content: MemoizedSingleYear, panel: "compare.this_year" as const },
    { title: "All Time", content: MemoizedMultiYear, panel: "compare.all_time" as const },
  ].filter((tab) => tab.title !== "");

  return (
    <PageLayout title="Compare Teams">
      <TabsSection loading={teams?.length === 0} error={false} tabs={tabs} />
    </PageLayout>
  );
};

export default Tabs;
