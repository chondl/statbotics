"use client";

import React, { useEffect, useState } from "react";

import { useRouter } from "next/router";

import { onStoredCopy } from "../api/storedCopies";
import DataStatus from "./DataStatus";

// The not-updated line of a page that draws a stored copy because the data address could
// not be read (F10.1), with the oldest such copy's time. Each address starts without it.
export default function StoredCopyNotice() {
  // A tab's hash is not another address.
  const address = useRouter().asPath.split("#")[0];
  const [storedAt, setStoredAt] = useState<number | null>(null);

  useEffect(() => {
    setStoredAt(null);
    return onStoredCopy((at) => setStoredAt((prev) => (prev === null || at < prev ? at : prev)));
  }, [address]);

  return storedAt === null ? null : (
    <DataStatus result={{ status: "ok", data: null, storedAt }} />
  );
}
