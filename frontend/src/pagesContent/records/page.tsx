"use client";

// The Records page: the All records view at /records and one board at /records/{board}.
// The address is the page's state (the Records interface, section 5): the page reads its
// parameters from it, writes them back fitted to the board, and reads one source for the
// view (core/records.ts).
import React, { useCallback, useContext, useEffect, useRef, useState } from "react";
import Select from "react-select";

import Link from "next/link";
import { useRouter } from "next/router";

import { RETRY_FAILED_MS, withoutKey } from "../../api/core/failedReads";
import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { recordsSource, sourceKey } from "../../api/core/records";
import { readRecords } from "../../api/records";
import CaHalfNote from "../../components/CaHalfNote";
import ContentDrawn from "../../components/ContentDrawn";
import DataStatus from "../../components/DataStatus";
import {
  canadaOptions,
  countryOptions,
  districtOptions,
  playoffOptions,
  usaOptions,
  weekOptions,
  yearOptions,
} from "../../components/filterConstants";
import { BREAKDOWN_YEARS, CURR_YEAR } from "../../constants";
import { classnames } from "../../utils";
import { AppContext } from "../context";
import NotFound from "../shared/notFound";
import AllRecords, { HoldersFile } from "./allRecords";
import BoardView, { BoardData } from "./board";
import { Board, GROUPS, boardBySlug, breakdownByYear } from "./boards";
import { OFFSEASON_WEEK, Params, ParamsContext, applyFilter, boardsOf, hrefFor, normalize } from "./logic";

// Content drawn: the attribute the page sets on its content once the data read for the
// view is on screen (rows, cards or an edge line). The one place the Records page marks
// it; a test waits for it.
export const DRAWN_ATTR = "data-records-drawn";

// Two addresses name the same view: same path, same parameters in the same order, however
// each is percent-encoded.
const sameAddress = (a: string, b: string) => {
  const parts = (s: string) => {
    const u = new URL(s, "http://records.invalid");
    return JSON.stringify([u.pathname, Array.from(u.searchParams.entries())]);
  };
  return parts(a) === parts(b);
};

const selectStyles = {
  menu: (provided: any) => ({ ...provided, zIndex: 9999 }),
};

function YearSelect({ board, params, onChoose }: { board: Board | null; params: Params; onChoose: (y: string) => void }) {
  const options = [...(board?.allTime ? [{ value: "all", label: "All time" }] : []), ...yearOptions];
  const label = params.year === "all" ? "All time" : String(params.year);
  return (
    <Select
      instanceId="records-year-select"
      className="w-32"
      styles={selectStyles}
      options={options}
      isSearchable={false}
      onChange={(e) => e && onChoose(e.value)}
      value={{ value: String(params.year), label }}
    />
  );
}

// Desktop: the four tabs and, under a board group's tab, its board buttons.
function Tabs({ board, params, ctx, offered }: { board: Board | null; params: Params; ctx: ParamsContext; offered: Board[] }) {
  const tab = (label: string, href: string, on: boolean) => (
    <Link
      key={label}
      href={href}
      className={classnames(
        "px-5 py-2 whitespace-nowrap border-t border-x rounded-t",
        on ? "text-gray-800 border-gray-200" : "text-blue-500 hover:text-blue-600 border-white border-b border-b-gray-200"
      )}
    >
      {label}
    </Link>
  );
  return (
    <div className="hidden md:block">
      <div className="flex">
        {tab("All records", hrefFor(null, params, ctx), board === null)}
        {GROUPS.map((g) => {
          const first = offered.find((b) => b.group === g.group) as Board;
          return tab(g.label, hrefFor(first, params, ctx), board?.group === g.group);
        })}
        <div className="flex-grow border-b border-gray-200" />
      </div>
      {board && (
        <div className="flex flex-wrap gap-2 pt-4">
          {offered
            .filter((b) => b.group === board.group)
            .map((b) => (
              <Link
                key={b.slug}
                href={hrefFor(b, params, ctx)}
                className={classnames(
                  "h-8 px-3.5 rounded-full border text-sm inline-flex items-center whitespace-nowrap",
                  b.slug === board.slug
                    ? "bg-blue-500 border-blue-500 text-white"
                    : "border-gray-300 text-gray-700 hover:bg-blue-50"
                )}
              >
                {b.title}
              </Link>
            ))}
        </div>
      )}
    </div>
  );
}

// Phone: one list naming the open board, with All records and every board under its group.
function BoardList({
  board,
  params,
  ctx,
  offered,
  go,
}: {
  board: Board | null;
  params: Params;
  ctx: ParamsContext;
  offered: Board[];
  go: (href: string) => void;
}) {
  return (
    <select
      aria-label="Board"
      className="md:hidden w-full h-11 mb-3 px-2 border border-gray-300 rounded bg-white text-base"
      value={board ? board.slug : ""}
      onChange={(e) => {
        const target = e.target.value ? boardBySlug(e.target.value) : null;
        go(hrefFor(target, params, ctx));
      }}
    >
      <option value="">All records</option>
      {GROUPS.map((g) => (
        <optgroup key={g.group} label={g.label}>
          {offered
            .filter((b) => b.group === g.group)
            .map((b) => (
              <option key={b.slug} value={b.slug}>
                {b.title}
              </option>
            ))}
        </optgroup>
      ))}
    </select>
  );
}

function Filters({ board, params, choose }: { board: Board; params: Params; choose: (key: string, v: string | number) => void }) {
  const items: { key: string; label: string; options: { value: any; label: string }[] }[] = [];
  if (board.weeks !== null && params.year !== "all") {
    items.push({
      key: "week",
      label: "Week",
      options: board.weeks === "every" ? weekOptions : weekOptions.filter((o) => o.value === "" || o.value === OFFSEASON_WEEK),
    });
  }
  if (board.region !== null) {
    items.push({ key: "country", label: "Country", options: countryOptions });
    const canada = params.country === "Canada";
    items.push({ key: "state", label: canada ? "Province" : "State", options: canada ? canadaOptions : usaOptions });
    if (board.region !== "listed") items.push({ key: "district", label: "District", options: districtOptions });
  }
  if (board.playoff) items.push({ key: "playoff", label: "Comp Level", options: playoffOptions });
  if (items.length === 0) return null;
  return (
    <div className="flex flex-wrap items-end justify-start md:justify-center gap-2 mt-3">
      {items.map((f) => {
        const current = (params as any)[f.key];
        const value = current === null ? "" : current;
        const found = f.options.find((o) => o.value === value);
        const label = value === "" ? f.label : found ? found.label : String(value);
        return (
          <Select
            key={f.key}
            instanceId={`records-filter-${f.key}`}
            className="text-xs md:text-sm w-[calc(50%-4px)] md:w-36 text-gray-800"
            isSearchable={false}
            styles={{
              ...selectStyles,
              singleValue: (provided: any) => ({ ...provided, color: value === "" ? "var(--select-hint)" : "var(--select-text)" }),
            }}
            options={f.options}
            onChange={(e: any) => e && choose(f.key, e.value)}
            value={{ value, label }}
          />
        );
      })}
    </div>
  );
}

const RecordsPage = ({ slug }: { slug: string | null }) => {
  const router = useRouter();
  const { year: appYear, setYear } = useContext(AppContext);
  const board = slug === null ? null : boardBySlug(slug);

  // What each season's record files say of its breakdown, once one was read.
  const [breakdowns, setBreakdowns] = useState<{ [year: number]: boolean }>({});
  const queryYear = Number(router.query.year);
  const known = Number.isFinite(queryYear) && queryYear in breakdowns ? breakdowns[queryYear] : null;
  const ctx: ParamsContext = {
    currYear: CURR_YEAR,
    currBreakdown: BREAKDOWN_YEARS.includes(CURR_YEAR),
    defaultYear: appYear,
    breakdown: known,
  };
  // The first client render is the exported HTML's: Next's router is ready at once at
  // /records with no query string (a page that is not dynamic), but the export rendered
  // it not ready, so the address is read only after hydration.
  const [hydrated, setHydrated] = useState(false);
  useEffect(() => setHydrated(true), []);
  const params =
    hydrated && router.isReady && (slug === null || board) ? normalize(board, router.query, ctx) : null;
  const want = params ? hrefFor(board, params) : null;

  useEffect(() => {
    document.title = board ? `${board.title} - Records - Statbotics` : "Records - Statbotics";
  }, [board]);

  // The address shows exactly the view's parameters.
  useEffect(() => {
    if (want && !sameAddress(router.asPath, want)) router.replace(want, undefined, { shallow: true, scroll: false });
  }, [want, router]);

  // The site's selected year follows the address.
  const shownYear = params?.year;
  useEffect(() => {
    if (typeof shownYear === "number" && shownYear !== appYear) setYear(shownYear);
  }, [shownYear, appYear, setYear]);

  // Results by the source they were read from; a failure is kept for RETRY_FAILED_MS.
  const source = params ? recordsSource(board, params, CURR_YEAR) : null;
  const key = source ? sourceKey(source) : null;
  const [results, setResults] = useState<ByKey<Fetched<any>>>({});
  const requested = useRef<Set<string>>(new Set());
  useEffect(() => {
    if (!source || key === null || requested.current.has(key)) return;
    requested.current.add(key);
    readRecords<any>(source).then((result) => {
      setResults((prev) => withResult(prev, key, result));
      if (result.status === "ok") {
        const data = result.data;
        if (typeof data?.year === "number" && typeof data?.breakdown === "boolean") {
          setBreakdowns((prev) => (prev[data.year] === data.breakdown ? prev : { ...prev, [data.year]: data.breakdown }));
        }
      } else {
        window.setTimeout(() => {
          requested.current.delete(key);
          setResults((prev) => (prev[key] === result ? withoutKey(prev, key) : prev));
        }, RETRY_FAILED_MS);
      }
    });
  }, [source, key, results]);
  const result = key === null ? null : resultAt(results, key);

  const go = useCallback((href: string) => router.push(href, undefined, { scroll: false }), [router]);

  // An address naming no board is known at once: its "not found" is the page's content.
  if (slug !== null && !board) return <NotFound type="Board" drawn />;

  const year = params?.year;
  const breakdown = typeof year === "number" ? known ?? breakdownByYear(year, ctx) : true;
  const offered = boardsOf(breakdown);

  const chooseYear = (value: string) => {
    if (!params) return;
    // Choosing a season again reads what failed again.
    const failed = Object.keys(results).filter((k) => results[k].status !== "ok");
    for (const k of failed) requested.current.delete(k);
    setResults((prev) => failed.reduce((acc, k) => withoutKey(acc, k), prev));
    go(hrefFor(board, { ...params, year: value === "all" ? "all" : Number(value) }, { ...ctx, breakdown: null }));
  };

  let content: React.ReactNode = null;
  if (params && result?.status === "ok") {
    content =
      board === null ? (
        <AllRecords file={result.data as HoldersFile} params={params} ctx={ctx} />
      ) : (
        <BoardView
          board={board}
          params={params}
          data={(source?.kind === "server" ? { kind: "server", records: result.data } : { kind: "file", file: result.data }) as BoardData}
          onSwitch={(k, v) => go(hrefFor(board, applyFilter(params, k, v)))}
        />
      );
  }

  return (
    <div className="w-full h-full flex-grow flex flex-col pt-4 md:pt-8 md:pb-4 px-2 md:px-4 min-w-0">
      <div className="w-full flex flex-row items-center justify-center gap-3 mb-4">
        {params && <YearSelect board={board} params={params} onChoose={chooseYear} />}
        <h1 className="text-2xl lg:text-3xl">Records</h1>
      </div>
      {params && (
        <div className="w-full min-w-0">
          <Tabs board={board} params={params} ctx={ctx} offered={offered} />
          <div className="md:border md:border-t-0 md:border-gray-200 md:p-4">
            <BoardList board={board} params={params} ctx={ctx} offered={offered} go={go} />
            {board && <Filters board={board} params={params} choose={(k, v) => go(hrefFor(board, applyFilter(params, k, v)))} />}
            <DataStatus result={result} />
            {result === null ? (
              <div className="w-full text-center text-gray-700 my-8">Loading…</div>
            ) : (
              content && (
                <div {...{ [DRAWN_ATTR]: "" }}>
                  {content}
                  <ContentDrawn />
                </div>
              )
            )}
            {typeof year === "number" && board && <CaHalfNote district={params.district} year={year} />}
          </div>
        </div>
      )}
    </div>
  );
};

export default RecordsPage;
