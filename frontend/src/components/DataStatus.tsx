import React from "react";

import { Fetched, MISSING_DATA_TEXT } from "../api/core/fetched";

// The status line a page shows where its main data would be when a prepared
// file could not be read. Renders nothing for ok, not_found or null.
export default function DataStatus({ result }: { result: Fetched<unknown> | null }) {
  if (!result || result.status !== "missing") return null;
  return (
    <div className="w-full flex justify-center my-8 text-gray-600" role="status">
      {MISSING_DATA_TEXT}
    </div>
  );
}

export { DataStatus };
