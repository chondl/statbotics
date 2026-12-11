"use client";

import React from "react";

import Link from "next/link";

import FollowButton from "../../components/FollowButton";
import {
  dateRange,
  daysBetween,
  numberText,
  ordinal,
  place,
  shortDate,
  thousands,
  top8View,
  weekFact,
} from "../../home/homeLogic";
import { HomeListing, HomeLiveEvent } from "../../types/home";
import { classnames } from "../../utils";
import { Card, MissingLine, SectionTitle, TeamCell } from "./parts";

function districtLabel(d: string | null, type: string): string | null {
  if (d) return `${d.toUpperCase()} District`;
  const t: { [k: string]: string } = {
    regional: "Regional",
    district: "District",
    district_cmp: "District Championship",
    cmp_division: "Championship",
    cmp_finals: "Championship",
    offseason: "Offseason",
  };
  return t[type] ?? null;
}

// Nothing listed this week: a card for each next event to start.
export function NothingListed({
  listing,
  live,
  today,
  followTeams,
  normalized,
  liveFailed,
}: {
  listing: HomeListing;
  live: { [key: string]: HomeLiveEvent };
  today: string;
  followTeams: number[];
  normalized: boolean;
  // The live file could not be read: the status line in place of the Top 8, and no
  // Schedule line.
  liveFailed: boolean;
}) {
  const nextKeys = listing.next.filter((k) => listing.events[k]);
  const later = listing.next_five.filter((e) => !nextKeys.includes(e.key));
  return (
    <>
      {nextKeys.map((k) => {
        const e = listing.events[k];
        const lv = live[k] ?? null;
        const days = daysBetween(today, e.start_date);
        const names: { [t: number]: string } = {};
        e.teams.forEach(([t, n]) => (names[t] = n));
        const top = top8View(lv, followTeams);
        const strength = listing.strength[k];
        const meta = [
          place({ city: null, state: e.state, country: e.country }) || place(e),
          `${dateRange(e.start_date, e.end_date)}, ${listing.year}`,
          e.week !== null ? `Week ${e.week}` : null,
          districtLabel(e.district, e.type),
        ]
          .filter((x) => x)
          .join(" · ");
        const facts: [string, string][] = [["Teams", String(e.teams.length)]];
        if (strength)
          facts.push([
            "Strength",
            `${ordinal(strength.rank)} of the ${thousands(strength.of)} events with teams listed, by Top 8 EPA`,
          ]);
        const week = weekFact(e, listing.preseason?.weeks);
        if (week) facts.push(week);
        if (!liveFailed) facts.push(["Schedule", lv && lv.upcoming.length ? "Posted" : "Not posted yet"]);
        return (
          <Card key={k}>
            <div className="flex flex-col md:flex-row md:justify-between md:items-start gap-1.5 md:gap-3 px-3 md:px-4 pt-2.5 md:pt-3 pb-2">
              <div className="min-w-0">
                <div className="text-[13px] font-bold tracking-wide uppercase text-gray-500">Next event</div>
                <Link href={`/event/${k}`} className="text-lg md:text-xl font-bold text-blue-600 leading-snug">
                  {e.name}
                </Link>
                <div className="text-sm text-gray-600 mt-0.5">{meta}</div>
              </div>
              <div className="flex items-center justify-between md:justify-end gap-2 flex-none">
                <span className="text-sm font-bold bg-blue-50 text-blue-800 rounded-full px-3 py-1 whitespace-nowrap">
                  {days > 1 ? `Starts in ${days} days` : days === 1 ? "Starts tomorrow" : "Starts today"}
                </span>
                <FollowButton kind="event" id={k} />
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5 md:gap-5 px-3 md:px-4 pt-1 pb-3">
              <div className="min-w-0">
                {liveFailed && <MissingLine />}
                {top.rows.length > 0 && (
                  <>
                    <SectionTitle>Top 8 by EPA</SectionTitle>
                    <table className="w-full table-fixed border-collapse text-sm">
                      <thead>
                        <tr className="border-b-2 border-gray-800">
                          <th className="w-8 py-1">#</th>
                          <th className="py-1 text-left">Team</th>
                          <th className="w-[120px] py-1">{normalized ? "Normalized EPA" : "EPA"}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {top.rows.concat(top.extra).map((r) => (
                          <tr
                            key={r.team}
                            className={classnames(
                              "border-b border-gray-200 h-10 md:h-[34px]",
                              r.followed ? "bg-yellow-50 font-bold" : ""
                            )}
                          >
                            <td className="text-center">{r.pos}</td>
                            <td className="overflow-hidden">
                              <TeamCell team={r.team} name={names[r.team] ?? ""} year={listing.year} />
                            </td>
                            <td className="text-center">
                              {numberText(r.epa, normalized ? 0 : 1)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </>
                )}
              </div>
              <div className="min-w-0">
                <SectionTitle>At a glance</SectionTitle>
                <ul className="text-sm">
                  {facts.map(([a, b]) => (
                    <li key={a} className="flex justify-between gap-3 py-1.5 border-b border-gray-200">
                      <span className="text-gray-600">{a}</span>
                      <span className="text-right">{b}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="min-w-0">
                {later.length > 0 && (
                  <>
                    <SectionTitle>Next to start after it</SectionTitle>
                    <ul className="text-sm">
                      {later.map((l) => (
                        <li key={l.key} className="flex justify-between gap-2 py-1.5 border-b border-gray-200">
                          <Link href={`/event/${l.key}`} className="text-blue-600 truncate">
                            {l.name}
                          </Link>
                          <span className="whitespace-nowrap text-gray-600">{shortDate(l.start_date)}</span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
                <div className="pt-2 text-sm">
                  <Link href={`/events?year=${listing.year}`} className="text-blue-600">
                    All {listing.year} events
                  </Link>
                </div>
              </div>
            </div>
          </Card>
        );
      })}
    </>
  );
}
