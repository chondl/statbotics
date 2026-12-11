import { MatchData } from "../types/data";
import { Fetched } from "./core/fetched";
import { eventKeyOfMatch, matchFromEvent } from "./core/paths";
import { getEvent } from "./event";

// A match is read from its event's file; a match absent from it is not found.
export async function getMatch(key: string): Promise<Fetched<MatchData>> {
  const result = await getEvent(eventKeyOfMatch(key));
  if (result.status !== "ok") return result;
  return matchFromEvent(result.data, key) as Fetched<MatchData>;
}
