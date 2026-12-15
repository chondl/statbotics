"use client";

import React from "react";

import { useRouter } from "next/router";

import SiteLayout from "../../layouts/siteLayout";
import RecordsPage from "../../pagesContent/records/page";

// One board, /records/{board}: one HTML file for the 19 boards (the export's shell
// `_shell/records-board`, rewritten to by public/_redirects).
const InnerPage = () => {
  const router = useRouter();
  const { board } = router.query;
  if (!router.isReady || typeof board !== "string") return <div className="flex-grow" />;
  return <RecordsPage slug={board} />;
};

const Page = () => (
  <SiteLayout>
    <InnerPage />
  </SiteLayout>
);

export default Page;
