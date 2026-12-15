import React from "react";

import ContentDrawn from "../../components/ContentDrawn";
import { BACKEND_URL } from "../../constants";

export const metadata = {
  title: "REST API - Statbotics",
};
const Page = () => {
  return (
    <>
      <ContentDrawn />
      <iframe src={BACKEND_URL.replace("/v3/site", "/docs")} className="w-full flex-grow" />
    </>
  );
};

export default Page;
