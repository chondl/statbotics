import React, { useEffect } from "react";

import { reportCaughtError } from "../../api/errorReports";

// The status line drawn where a part of the page would be when its code could not be loaded
// or could not start: a lazily loaded tab or chart whose script did not load, or a
// simulation worker that did not start. The page's other parts keep working.
export const PART_NOT_LOADED_TEXT =
  "Could not load this part of the page. Reload the page to load it again.";

export const PartNotLoaded = () => (
  <div className="w-full flex justify-center my-8 text-gray-600" role="status">
    {PART_NOT_LOADED_TEXT}
  </div>
);

// Drawn in a tab while its code or its data loads. As the `loading` of `next/dynamic`, it is
// given the import's `error` when the code could not be loaded (a script file not served):
// it then shows the status line and reports the error once, instead of loading for ever.
const TabLoading = ({ error }: { error?: Error | null } = {}) => {
  useEffect(() => {
    if (error) reportCaughtError(error);
  }, [error]);
  if (error) return <PartNotLoaded />;
  return (
    <div className="w-full flex flex-col items-center justify-center">
      <div className="text-gray-700 mt-4">Loading data, please wait...</div>
    </div>
  );
};

// The `loading` of a lazily loaded part drawn inside a tab (a chart): nothing while it loads,
// the status line and one report when its code could not be loaded.
export const PartLoading = ({ error }: { error?: Error | null }) =>
  error ? <TabLoading error={error} /> : null;

// The error a worker's `error` event reports: an Event with no message when its script did
// not load (a 404), an ErrorEvent with the message when its code threw.
export function workerError(name: string, evt: Event): Error {
  const message =
    evt instanceof ErrorEvent && evt.message ? evt.message : "its script did not load or start";
  return new Error(`${name} worker failed: ${message}`);
}

export default TabLoading;
