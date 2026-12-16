"use client";

import React, { useCallback, useEffect, useState } from "react";

import { useRouter } from "next/router";

import { validateFilters } from "../../components/filter";
import { CURR_YEAR } from "../../constants";
import SiteLayout from "../../layouts/siteLayout";
import { recordsRedirect } from "../../pagesContent/matches/recordsRedirect";
import Tabs from "../../pagesContent/matches/tabs";
import PageLayout from "../../pagesContent/shared/layout";

const InnerPage = () => {
  const router = useRouter();
  const { week, country, state, district } = router.query;

  useEffect(() => {
    document.title = "Matches - Statbotics";
  }, []);

  // R4.8: the Noteworthy tab and a past season's Matches page open the Records page. The
  // page decides from its own address (the hash never reaches a server) and replaces the
  // history entry, so Back does not return here. Nothing is drawn until it has decided.
  const [stays, setStays] = useState(false);
  useEffect(() => {
    const target = recordsRedirect(window.location, CURR_YEAR);
    if (target === null) setStays(true);
    else router.replace(target);
  }, [router]);

  const getFilters = useCallback(() => {
    const filters = {
      week,
      country,
      state,
      district,
      playoff: "",
      filterMatches: 15,
      sortMatches: "max_epa",
      refresh: 0,
    };

    return validateFilters(filters, ["week", "country", "state", "district"], ["", "", "", ""]);
  }, [week, country, state, district]);

  const [filters, setFilters] = useState(getFilters);

  useEffect(() => {
    setFilters(getFilters());
  }, [getFilters]);

  return (
    <PageLayout title="Matches">
      {stays && <Tabs error={false} filters={filters} setFilters={setFilters} />}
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
