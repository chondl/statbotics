"use client";

import React, { useEffect } from "react";

import Link from "next/link";

import { MISSING_DATA_TEXT, ReadNote } from "../../api/core/fetched";
import { reportStatusLine } from "../../api/errorReports";
import { HelpButton } from "../../components/Help/HelpButton";
import { TeamIcon } from "../../components/TeamIcon";
import { classnames } from "../../utils";

// Pieces shared by the home page's states.

export function Intro() {
  return (
    <div className="w-full flex flex-col md:flex-row md:items-center gap-2 md:gap-6 px-3 py-2.5 md:px-4 md:py-3 border border-gray-200 rounded bg-gray-50 mb-4">
      <div
        className={classnames(
          "hidden md:block text-2xl font-thin whitespace-nowrap",
          "text-transparent bg-clip-text bg-gradient-to-r from-gradientRed via-violet-500 to-gradientBlue"
        )}
      >
        Modernizing FRC Data Analytics
      </div>
      <p className="flex-1 text-sm md:text-[15px] text-gray-800">
        The <strong>Expected Points Added (EPA)</strong> metric is a highly predictive measure of
        team performance. Use our live-updating data to find actionable insights or analyze
        historical trends.
      </p>
      <div className="flex gap-3 flex-none">
        <Link
          href="/teams"
          className="flex-1 md:flex-none text-center text-sm md:text-[15px] py-2.5 md:py-2 px-2 md:px-5 rounded-sm bg-gray-700 hover:bg-gray-800 text-white whitespace-nowrap"
        >
          Explore Teams
        </Link>
        <Link
          href="/blog"
          className="flex-1 md:flex-none text-center text-sm md:text-[15px] py-2.5 md:py-2 px-2 md:px-5 rounded-sm bg-gray-100 hover:bg-gray-200 text-gray-800 whitespace-nowrap"
        >
          Read Blog
        </Link>
      </div>
    </div>
  );
}

// The page's first title line: the heading, the Updated line and the help button.
export function HeadLine({
  title,
  updated,
}: {
  title: string;
  updated: { tone: "green" | "amber"; text: string } | null;
}) {
  return (
    <div className="w-full flex flex-wrap items-center justify-between gap-x-3 mt-6 mb-3 md:mt-9 md:mb-4">
      <h2 className="text-xl md:text-2xl font-bold leading-tight whitespace-nowrap">{title}</h2>
      <div className="ml-auto flex items-center gap-1.5 text-[13px] md:text-sm text-gray-600">
        {updated && (
          <span className="flex items-center gap-1.5" role="status">
            <span
              aria-hidden="true"
              className={classnames(
                "inline-block w-2 h-2 rounded-full flex-none",
                updated.tone === "green" ? "bg-green-500" : "bg-amber-500"
              )}
            />
            <span className={updated.tone === "amber" ? "text-amber-800" : ""}>{updated.text}</span>
          </span>
        )}
        <HelpButton panel="home" />
      </div>
    </div>
  );
}

export function Note({ children, tone }: { children: React.ReactNode; tone?: "break" }) {
  return (
    <div
      className={classnames(
        "text-sm rounded border px-2.5 py-1.5",
        tone === "break"
          ? "bg-orange-50 border-orange-200 text-orange-900 mb-1.5"
          : "bg-gray-50 border-gray-200 text-gray-700"
      )}
    >
      {children}
    </div>
  );
}

// The file a status line stands for, and the answer's status (null when none arrived).
export type StatusLineOf = { path: string; httpStatus: number | null; read?: ReadNote };

// The status line (spec item 16) where a part of the page would be, at the page's size.
// Given the file it stands for, it is reported like DataStatus's (requirements F13.6); a
// part that could not be drawn (Contain) reports its error instead.
export function MissingLine({ of }: { of?: StatusLineOf | null }) {
  const path = of?.path;
  const httpStatus = of ? of.httpStatus : undefined;
  const read = of?.read;
  useEffect(() => {
    if (path !== undefined && httpStatus !== undefined) reportStatusLine(path, httpStatus, read);
  }, [path, httpStatus, read]);
  return (
    <div className="px-3 py-2 text-sm text-gray-600" role="status">
      {MISSING_DATA_TEXT}
    </div>
  );
}

export function TeamCell({ team, name, year }: { team: number; name: string; year: number }) {
  return (
    <div className="flex items-center gap-1 md:gap-1.5 min-w-0">
      <TeamIcon team={team} year={year} size={20} />
      <Link href={`/team/${team}`} className="text-blue-600 flex-none">
        {team}
      </Link>
      <span className="text-gray-600 min-w-0 truncate" title={name}>
        {name}
      </span>
    </div>
  );
}

export function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="text-base font-bold mb-2.5">{children}</h3>;
}

export function Card({ children }: { children: React.ReactNode }) {
  return (
    <section className="border border-gray-200 rounded shadow-sm bg-white mb-6 md:mb-8">{children}</section>
  );
}
