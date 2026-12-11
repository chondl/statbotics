// STUB made by FE-4 so the home page builds before FE-2's file lands (contract 5.4).
// FE-2 owns this file: at merge, take FE-2's version. This stub gives the webcast link
// from `video` only; `live` is left to the caller.
import type { APIEvent } from "../types/api";

export type QuickLink = { kind: "tba" | "first" | "webcast"; href: string; live?: boolean };

export function eventLinks(e: APIEvent, now: Date): QuickLink[] {
  const links: QuickLink[] = [{ kind: "tba", href: `https://www.thebluealliance.com/event/${e.key}` }];
  if (e.video) links.push({ kind: "webcast", href: e.video });
  return links;
}

export function teamLinks(team: number, year: number): QuickLink[] {
  return [{ kind: "tba", href: `https://www.thebluealliance.com/team/${team}/${year}` }];
}
