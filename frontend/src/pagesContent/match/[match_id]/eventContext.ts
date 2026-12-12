import { useEffect, useState } from "react";

import { getEvent } from "../../../api/event";
import { EventData } from "../../../types/data";

// The match page's event file, for what the match alone does not carry: the alliance list
// (chip names), the round headings and the event's other matches (the arrows). The match
// itself was read from this file; readFreshOrSettled keeps it in memory while it is
// current, so this read makes no second request (tests/store.test.mjs, "two reads of one
// file make one request").
export function useEventFile(eventKey: string | undefined): EventData | null {
  const [eventData, setEventData] = useState<EventData | null>(null);
  useEffect(() => {
    if (!eventKey) return;
    let cancelled = false;
    getEvent(eventKey).then((result) => {
      if (!cancelled && result.status === "ok") setEventData(result.data);
    });
    return () => {
      cancelled = true;
    };
  }, [eventKey]);
  return eventData?.event?.key === eventKey ? eventData : null;
}
