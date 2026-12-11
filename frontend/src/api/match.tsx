import { MatchData } from "../types/data";
import { Fetched } from "./core/fetched";
import { getEvent } from "./event";

// A match is read from its event's file; a match absent from it is not found.
export async function getMatch(key: string): Promise<Fetched<MatchData>> {
  const result = await getEvent(key.split("_")[0]);
  if (result.status !== "ok") return result;
  const eventData = result.data;
  const match = eventData.matches.find((m) => m.key === key);
  if (!match) return { status: "not_found" };
  return {
    status: "ok",
    data: {
      year: eventData.year,
      event: eventData.event,
      team_events: eventData.team_events,
      match,
      team_matches: eventData.team_matches.filter((tm) => tm.match === key),
    },
  };
}
