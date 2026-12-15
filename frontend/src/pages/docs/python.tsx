import React from "react";

import Link from "next/link";

import ContentDrawn from "../../components/ContentDrawn";
import { PUBLIC_API_URL } from "../../constants";

export const metadata = {
  title: "Python API - Statbotics",
};

const Page = () => {
  return (
    <div className="w-full flex-grow flex flex-col">
      <ContentDrawn />
      <p className="w-4/5 mx-auto py-3 text-sm text-gray-700">
        This package calls statbotics.io unless told otherwise. To use this site&apos;s API, set{" "}
        <code>sb.BASE_URL = &quot;{PUBLIC_API_URL}&quot;</code> after creating the client. See the{" "}
        <Link href="/docs/api" className="text_link text-blue-500">
          API page
        </Link>
        .
      </p>
      <iframe src="https://statbotics.readthedocs.io/en/latest/" className="w-full flex-grow" />
    </div>
  );
};

export default Page;
