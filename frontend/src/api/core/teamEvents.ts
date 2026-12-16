// `team_to_events`, each current-season team's events, read by the Events page for a reader
// who follows a team (the Events order, R3.6). Import-free, erasable TypeScript.
import type { Freshness } from "./store";
import type { UnsettledWindow } from "./freshness";
// @ts-ignore TS2691: the ".ts" extension lets node's test runner load this module unbundled.
import { OWN_WINDOWS } from "./store.ts";

export const TEAM_EVENTS_PATH = "team_to_events";

export type TeamEventsFile = {
  teams: { [team: string]: string[] };
  unsettled: UnsettledWindow[];
};

// The file carries the season windows of the events `events/{year}` holds in `unsettled`,
// so it is fresh and settled exactly when the season's events file is
// (`seasonEventsFreshness`): a team registered during the season is found. A copy without
// them is missing data, as for every season-wide file.
export const teamEventsFreshness: Freshness<TeamEventsFile> = OWN_WINDOWS;
