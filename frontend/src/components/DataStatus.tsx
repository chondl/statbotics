import React from "react";

import { Fetched, MISSING_DATA_TEXT, notUpdatedText } from "../api/core/fetched";

// The status line a page shows where its main data would be when a prepared
// file could not be read; for a stored copy drawn because the read failed, the
// not-updated line with the copy's time. Renders nothing for ok, not_found or null.
export default function DataStatus({ result }: { result: Fetched<unknown> | null }) {
  if (result?.status === "ok" && result.storedAt !== undefined) {
    return (
      <div className="w-full flex justify-center my-8 text-gray-600" role="status">
        {notUpdatedText(result.storedAt)}
      </div>
    );
  }
  if (!result || result.status !== "missing") return null;
  return (
    <div className="w-full flex justify-center my-8 text-gray-600" role="status">
      {MISSING_DATA_TEXT}
    </div>
  );
}

export { DataStatus };
