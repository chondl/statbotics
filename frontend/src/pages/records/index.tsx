"use client";

import React from "react";

import SiteLayout from "../../layouts/siteLayout";
import RecordsPage from "../../pagesContent/records/page";

// The All records view.
const Page = () => (
  <SiteLayout>
    <RecordsPage slug={null} />
  </SiteLayout>
);

export default Page;
