import React, { useEffect } from "react";

import { Fetched, MISSING_DATA_TEXT, notUpdatedText } from "../api/core/fetched";
import { reportStatusLine } from "../api/errorReports";
import ContentDrawn from "./ContentDrawn";

// The status line a page shows where its main data would be when a prepared
// file could not be read; for a stored copy drawn because the read failed, the
// not-updated line with the copy's time (requirements F10.1). Renders nothing for
// ok, not_found or null. Each status line shown is reported, with the file's path
// and the answer's status (requirements F13.6).
export default function DataStatus({ result }: { result: Fetched<unknown> | null }) {
  const missing = result?.status === "missing" ? result : null;
  const path = missing?.path;
  const httpStatus = missing ? missing.httpStatus ?? null : undefined;
  // What the read asked for (the address, the index's cycle, whether it read the index again).
  const read = missing?.read;
  useEffect(() => {
    if (path !== undefined) reportStatusLine(path, httpStatus, read);
  }, [path, httpStatus, read]);
  if (result?.status === "ok" && result.storedAt !== undefined) {
    return (
      <div className="w-full flex justify-center my-8 text-gray-600" role="status">
        {notUpdatedText(result.storedAt)}
      </div>
    );
  }
  if (!missing) return null;
  // The status line is the page's content.
  return (
    <div className="w-full flex justify-center my-8 text-gray-600" role="status">
      {MISSING_DATA_TEXT}
      <ContentDrawn />
    </div>
  );
}

export { DataStatus };
