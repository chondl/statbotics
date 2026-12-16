"use client";

import React from "react";

import Link from "next/link";

import {
  championList,
  countriesText,
  dateRange,
  daysBetween,
  numberText,
  shortDate,
  teamsByCountryText,
  thousands,
  typesText,
  weekTypesText,
} from "../../home/homeLogic";
import { HomePreseason } from "../../types/home";
import { Card, SectionTitle, TeamCell } from "./parts";

function Facts({ facts }: { facts: [string, React.ReactNode][] }) {
  return (
    <ul className="text-sm">
      {facts.map(([k, v]) => (
        <li key={k} className="flex justify-between gap-3 py-1.5 border-b border-gray-200">
          <span className="text-gray-600">{k}</span>
          <span className="text-right">{v}</span>
        </li>
      ))}
    </ul>
  );
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="border border-gray-200 rounded px-3 py-2 flex flex-col">
      <b className="text-2xl leading-tight">{value}</b>
      <span className="text-sm text-gray-600">{label}</span>
    </div>
  );
}

export function Preseason({
  year,
  pre,
  today,
  teamNames,
}: {
  year: number;
  pre: HomePreseason;
  today: string;
  teamNames: { [team: number]: string };
}) {
  const days = pre.first_start_date ? daysBetween(today, pre.first_start_date) : null;
  const maxWeek = Math.max(1, ...pre.weeks.map((w) => w.events));
  const champ = pre.championship;
  const facts: [string, React.ReactNode][] = [
    ["Events", typesText(pre.events_by_type)],
    ["Teams by country", teamsByCountryText(pre.teams_by_country)],
  ];
  if (champ) {
    const where = [champ.city, champ.state].filter((x) => x).join(", ");
    facts.push([
      "Championship",
      [dateRange(champ.start_date, champ.end_date), where].filter((x) => x).join(", "),
    ]);
  }
  const last = year - 1;
  return (
    <>
      <Card>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 md:gap-4 px-4 md:px-6 pt-4 md:pt-6 pb-5">
          <Stat value={thousands(pre.counts.events)} label="events" />
          <Stat value={thousands(pre.counts.teams)} label="teams" />
          <Stat value={thousands(pre.counts.rookies)} label="rookie teams" />
          {days !== null && days > 0 ? (
            <Stat value={`${days} ${days === 1 ? "day" : "days"}`} label="to the first event" />
          ) : (
            <Stat value={thousands(pre.counts.countries)} label="countries" />
          )}
        </div>
        <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-6 md:gap-12 px-4 md:px-6 pt-2 pb-4 md:pb-6">
          <div className="min-w-0">
            <SectionTitle>Calendar by week</SectionTitle>
            {/* A week's types line is one line: under the week's first line until the
                calendar is wide enough (a window of 1280 px) for a column that holds it. */}
            {pre.weeks.map((w) => (
              <Link
                key={w.week}
                href={`/events?year=${year}&week=${w.week}`}
                className="grid grid-cols-[58px_minmax(0,1fr)_72px] md:grid-cols-[64px_168px_minmax(0,1fr)] xl:grid-cols-[64px_168px_minmax(0,1fr)_minmax(min-content,1.3fr)] gap-x-2 md:gap-x-2.5 gap-y-0.5 items-center py-2 md:py-1.5 min-h-[48px] -mx-3 px-3 rounded border-b border-gray-200 text-sm hover:bg-blue-100"
              >
                <span className="text-blue-600 font-bold">Week {w.week}</span>
                <span className="text-[13px] md:text-sm">{dateRange(w.first_start, w.last_start)}</span>
                <span className="flex items-center gap-1.5">
                  <i
                    className="block h-3 bg-blue-500 rounded-sm"
                    style={{ width: `${Math.round((100 * w.events) / maxWeek)}%` }}
                  />
                  <em className="not-italic font-bold">{w.events}</em>
                </span>
                <span className="col-span-3 xl:col-span-1 text-[13px] leading-tight text-gray-700 md:text-gray-800">
                  <span className="block xl:whitespace-nowrap">{weekTypesText(w.types)}</span>
                  <span
                    className="text-xs text-gray-500 overflow-hidden"
                    style={{ display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical" }}
                  >
                    {countriesText(w.countries)}
                  </span>
                </span>
              </Link>
            ))}
          </div>
          <div className="min-w-0">
            <SectionTitle>At a glance</SectionTitle>
            <Facts facts={facts} />
            <h3 className="text-base font-bold mt-8 mb-2.5">First events</h3>
            <ul className="text-sm">
              {pre.first_events.map((e) => (
                <li key={e.key} className="flex justify-between gap-2 py-1.5 border-b border-gray-200">
                  <Link href={`/event/${e.key}`} className="text-blue-600 truncate">
                    {e.name}
                  </Link>
                  <span className="whitespace-nowrap text-gray-600">{shortDate(e.start_date)}</span>
                </li>
              ))}
            </ul>
            <div className="pt-2 text-sm">
              <Link href={`/events?year=${year}`} className="text-blue-600">
                All {thousands(pre.counts.events)} events of {year}
              </Link>
            </div>
          </div>
        </div>
      </Card>
      <Card>
        <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)] gap-6 md:gap-12 p-4 md:p-6">
          <div className="min-w-0">
            <SectionTitle>Top 10 projected teams</SectionTitle>
            <table className="w-full table-fixed border-collapse text-sm">
              <thead>
                <tr className="border-b-2 border-gray-800">
                  <th className="w-8 py-1">#</th>
                  <th className="py-1 text-left">Team</th>
                  <th className="w-[84px] md:w-[120px] py-1">Normalized EPA</th>
                  <th className="py-1 text-left">First event</th>
                </tr>
              </thead>
              <tbody>
                {pre.top_projected.map((t, i) => (
                  <tr key={t.team} className="border-b border-gray-200 h-10 md:h-[34px]">
                    <td className="text-center">{i + 1}</td>
                    <td className="overflow-hidden">
                      <TeamCell team={t.team} name={t.name} year={year} />
                    </td>
                    <td className="text-center">{numberText(t.norm_epa, 0)}</td>
                    <td className="overflow-hidden leading-4">
                      {t.first_event && (
                        <>
                          <Link href={`/event/${t.first_event.key}`} className="block text-blue-600 truncate">
                            {t.first_event.name}
                          </Link>
                          {t.first_event.week !== null && (
                            <span className="text-xs text-gray-600">Week {t.first_event.week}</span>
                          )}
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="pt-2 text-sm">
              <Link href={`/teams?year=${year}`} className="text-blue-600">
                All {thousands(pre.counts.teams)} teams
              </Link>
            </div>
          </div>
          <div className="min-w-0">
            <SectionTitle>Last season: {last}</SectionTitle>
            {pre.last_champions && (
              <div className="text-sm rounded border border-gray-200 bg-gray-50 px-2.5 py-1.5 mb-3">
                <b>Champions:</b>{" "}
                {championList(pre.last_champions, teamNames).map(({ team, name }, i) => (
                  <React.Fragment key={team}>
                    {i > 0 && ", "}
                    <Link href={`/team/${team}/${last}`} className="text-blue-600">
                      {team}
                    </Link>
                    {name ? ` ${name}` : ""}
                  </React.Fragment>
                ))}
              </div>
            )}
            <table className="w-full table-fixed border-collapse text-sm">
              <thead>
                <tr className="border-b-2 border-gray-800">
                  <th className="w-8 py-1">#</th>
                  <th className="py-1 text-left">Team</th>
                  <th className="w-[120px] py-1">Normalized EPA</th>
                </tr>
              </thead>
              <tbody>
                {pre.last_top.map((t, i) => (
                  <tr key={t.team} className="border-b border-gray-200 h-10 md:h-[34px]">
                    <td className="text-center">{i + 1}</td>
                    <td className="overflow-hidden">
                      <TeamCell team={t.team} name={t.name} year={last} />
                    </td>
                    <td className="text-center">{numberText(t.norm_epa, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex justify-between pt-2 text-sm">
              <Link href={`/teams?year=${last}`} className="text-blue-600">
                {last} teams
              </Link>
              <Link href={`/events?year=${last}`} className="text-blue-600">
                {last} events
              </Link>
            </div>
          </div>
        </div>
      </Card>
    </>
  );
}
