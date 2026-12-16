import React, { useEffect, useRef, useState } from "react";
import { BsTwitch } from "react-icons/bs";

import Image from "next/image";
import Link from "next/link";

import { Fetched } from "../../api/core/fetched";
import { ByKey, resultAt, withResult } from "../../api/core/keyed";
import { UpcomingSort, getUpcomingMatches } from "../../api/matches";
import { getFilteredUpcomingMatches } from "../../api/serverExceptions";
import ContentDrawn from "../../components/ContentDrawn";
import DataStatus from "../../components/DataStatus";
import MatchTable from "../../components/MatchTable";
import { FilterBar } from "../../components/filterBar";
import { matchLabel } from "../../components/matchNames";
import { CURR_YEAR } from "../../constants";
import { APIMatch } from "../../types/api";
import { truncate } from "../../utils";

type MatchData = {
  match: APIMatch;
  event_name: string;
}[];

const UpcomingMatch = ({ match }: { match: { match: APIMatch; event_name: string } }) => {
  const eventId = match.match.event;

  return (
    <div key={match.match.key} className="w-full">
      <div className="w-full flex flex-wrap items-center justify-center text-lg mb-2">
        <Link
          className="font-bold mr-1 underline text-blue-600 hover:text-blue-700 cursor-pointer"
          href={`/event/${eventId}`}
        >
          {truncate(match.event_name, 30)}
        </Link>
        {" - "}
        {matchLabel(match.match)}
        <div className="flex ml-4">
          <Link
            href={"https://www.thebluealliance.com/event/" + eventId}
            rel="noopener noreferrer"
            target="_blank"
          >
            <Image src="/tba.png" alt="TBA" height={24} width={24} />
          </Link>
          <Link
            href={"https://www.thebluealliance.com/gameday/" + eventId}
            rel="noopener noreferrer"
            target="_blank"
            className="ml-2 text-sm"
            style={{ color: "#9146FD" }}
          >
            <BsTwitch className="text-2xl" size={24} />
          </Link>
        </div>
      </div>
      <div className="w-full md:w-2/3 lg:w-1/2 overflow-x-scroll scrollbar-hide mx-auto">
        <MatchTable
          year={CURR_YEAR}
          teamNum={0}
          matches={[match.match]}
          showHeaders={true}
          showSubHeaders={false}
          showVideo={false}
          stacked={true}
          showChips={false}
        />
      </div>
    </div>
  );
};

const defaultFilters = {
  country: "",
  state: "",
  district: "",
  vbar: "", // draws vertical bar
  playoff: "",
  filterMatches: "",
  sortMatches: "predicted_time",
  refresh: 0,
};

const UpcomingMatches = ({
  filters,
  setFilters,
}: {
  filters: { [key: string]: any };
  setFilters: (filters: { [key: string]: any }) => void;
}) => {
  const actualFilters: { [key: string]: any } = Object.keys(defaultFilters).reduce(
    (acc, key) => ({ ...acc, [key]: filters[key] || defaultFilters[key] }),
    {}
  );

  // Results by the filters they were read for (the refresh button is one of them), so a
  // read that answers after the visitor has changed a filter never shows under it.
  const key = JSON.stringify(actualFilters);
  const [results, setResults] = useState<ByKey<Fetched<MatchData>>>({});
  const requested = useRef<Set<string>>(new Set());
  const result = resultAt(results, key);
  const loading = result === null;
  const error = result !== null && result.status !== "ok";
  const data: MatchData | null = result?.status === "ok" ? result.data : null;

  useEffect(() => {
    if (requested.current.has(key)) {
      return;
    }
    requested.current.add(key);

    const { country, state, district, playoff, filterMatches, sortMatches } = actualFilters;
    const filtered = !!(country || state || district || playoff || filterMatches);
    const request = filtered
      ? getFilteredUpcomingMatches(
          {
            country: country || null,
            state: state || null,
            district: district || null,
            elim: playoff || null,
            minutes: filterMatches || null,
          },
          sortMatches
        )
      : getUpcomingMatches(sortMatches as UpcomingSort);
    request.then((fetched) => {
      setResults((prev) => withResult(prev, key, fetched as Fetched<MatchData>));
    });
  }, [key, actualFilters]);

  if (error) {
    // The read's own result: its file's path and the answer's status are reported. A
    // not_found answer draws nothing more: the tab as it is is the content.
    return (
      <>
        {result?.status === "not_found" && <ContentDrawn />}
        <DataStatus result={result} />
      </>
    );
  }

  return (
    <div className="flex flex-col">
      <FilterBar defaultFilters={defaultFilters} filters={actualFilters} setFilters={setFilters} />
      <div className="mt-8 flex flex-col gap-8">
        {!loading && <ContentDrawn />}
        {data && data?.length > 0 && !loading ? (
          data.map((match) => <UpcomingMatch key={match.match.key} match={match} />)
        ) : (
          <div className="w-full flex-grow flex flex-col items-center justify-center">
            <div className="text-gray-700 mt-4">
              {loading ? "Loading data, please wait..." : "No upcoming matches"}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};

export default UpcomingMatches;
