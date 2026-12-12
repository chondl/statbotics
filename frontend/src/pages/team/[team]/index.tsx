"use client";

import React, { useEffect } from "react";

import { useRouter } from "next/router";

import { teamPageYear } from "../../../api/core/pageReads";
import { CURR_YEAR } from "../../../constants";
import SiteLayout from "../../../layouts/siteLayout";
import PageContent from "../../../pagesContent/team/main";

const InnerPage = () => {
  const router = useRouter();
  const { team } = router.query;
  const paramYear = teamPageYear(undefined, CURR_YEAR);

  useEffect(() => {
    document.title = `Team ${team} - Statbotics`;
  }, [team]);

  // The static export renders this page with no query: wait for the address.
  if (!router.isReady) return null;

  return <PageContent team={Number(team)} paramYear={paramYear} />;
};

const Page = () => {
  return (
    <SiteLayout>
      <InnerPage />
    </SiteLayout>
  );
};

export default Page;
