"use client";

import { useEffect, useState } from "react";

import { CURR_YEAR } from "../constants";
import {
  FollowState,
  dropOtherSeasons,
  emptyFollow,
  readFollow,
  setRow,
  toggleEvent,
  toggleTeam,
  writeFollow,
} from "./follow";

// One copy of the follow state per page, shared by every Follow button and the home page,
// kept in localStorage. When storage is blocked, follows work for the visit only.

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch (e) {
    return null;
  }
}

let state: FollowState | null = null;
const listeners = new Set<(s: FollowState) => void>();

function current(): FollowState {
  if (state === null) state = dropOtherSeasons(readFollow(storage()), CURR_YEAR);
  return state;
}

function update(next: FollowState) {
  state = next;
  writeFollow(storage(), next);
  listeners.forEach((l) => l(next));
}

// Whether the reader follows a team now (head starts read team_to_events for one).
export function followsTeam(): boolean {
  return current().teams.length > 0;
}

export const followActions = {
  toggleEvent: (key: string) => update(toggleEvent(current(), key)),
  toggleTeam: (team: number) => update(toggleTeam(current(), team)),
  setRow: (key: string, open: boolean) => update(setRow(current(), key, open)),
};

// Returns the empty state until mounted, so the server-rendered page and the first
// client render agree; `ready` turns true once the stored state is read.
export function useFollow(): { follow: FollowState; ready: boolean } {
  const [s, setS] = useState<FollowState>(emptyFollow());
  const [ready, setReady] = useState(false);
  useEffect(() => {
    setS(current());
    setReady(true);
    listeners.add(setS);
    // Another tab changed the follows.
    const onStorage = (e: StorageEvent) => {
      if (e.key && e.key.startsWith("statbotics.follow")) {
        state = null;
        const next = current();
        listeners.forEach((l) => l(next));
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      listeners.delete(setS);
      window.removeEventListener("storage", onStorage);
    };
  }, []);
  return { follow: s, ready };
}
