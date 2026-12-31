import React from "react";
import { BsArrowLeft, BsArrowRight } from "react-icons/bs";

import Link from "next/link";

import { neighbors, playOrder, roundLabel } from "../../../components/matchGroups";
import { chipTitle, matchHeading, matchLabel } from "../../../components/matchNames";
import { APIMatch } from "../../../types/api";
import { EventData, MatchData } from "../../../types/data";
import { formatEventName } from "../../../utils";

// Today's arrows, used until the event file is read: qualification matches only.
function qualNeighbors(match: APIMatch, qualMatches: number) {
  const key = (n: number) => `${match.event}_qm${n}`;
  return {
    prev: !match.elim && match.match_number > 1 ? key(match.match_number - 1) : null,
    next: !match.elim && match.match_number < qualMatches ? key(match.match_number + 1) : null,
  };
}

const Arrow = ({ target, label, dir }: { target: APIMatch | string | null; label: string; dir: "prev" | "next" }) => {
  const Icon = dir === "prev" ? BsArrowLeft : BsArrowRight;
  const margin = dir === "prev" ? "flex-none mr-4 md:mr-16" : "flex-none ml-4 md:ml-16";
  if (!target) return <Icon className={`text-3xl lg:text-4xl invisible ${margin}`} />;
  const key = typeof target === "string" ? target : target.key;
  const name = typeof target === "string" ? null : matchLabel(target);
  return (
    <Link
      href={`/match/${key}`}
      className={margin}
      aria-label={name ? `${label}: ${name}` : label}
      title={name ?? undefined}
    >
      <Icon className="text-3xl lg:text-4xl text_link" />
    </Link>
  );
};

const SidePill = ({ color, text }: { color: "red" | "blue"; text: string }) => (
  <span
    className="inline-flex items-center px-2.5 py-0.5 rounded-full text-[15px]"
    style={
      color === "red"
        ? { backgroundColor: "var(--light-red)", color: "var(--pill-red)" }
        : { backgroundColor: "var(--light-blue)", color: "var(--pill-blue)" }
    }
  >
    {color === "red" ? "Red" : "Blue"}: {text}
  </span>
);

// The match name, the event under it, and for a playoff match the round and which alliance
// is on each side (spec item 12). The arrows step through the event's matches in play order.
const MatchHeader = ({ data, eventData }: { data: MatchData; eventData: EventData | null }) => {
  const match = data.match;
  const truncatedEventName = formatEventName(data.event.name, 40);

  let prev: APIMatch | string | null;
  let next: APIMatch | string | null;
  if (eventData) {
    ({ prev, next } = neighbors(playOrder(eventData.matches, eventData.playoff_groups), match.key));
  } else {
    ({ prev, next } = qualNeighbors(match, data.event.qual_matches));
  }

  const round = roundLabel(match, eventData?.playoff_groups);
  const alliances = eventData?.alliances;
  const red = match.red_alliance ? chipTitle(match.red_alliance, alliances) : null;
  const blue = match.blue_alliance ? chipTitle(match.blue_alliance, alliances) : null;

  return (
    <>
      <div className="w-full flex flex-row justify-center items-center mb-2">
        <Arrow target={prev} label="Previous match" dir="prev" />
        <div className="flex flex-col items-center text-center">
          <p className="text-3xl lg:text-4xl">{matchHeading(match)}</p>
          <Link href={`/event/${match.event}`} className="lg:text-2xl text_link">
            {truncatedEventName}
          </Link>
        </div>
        <Arrow target={next} label="Next match" dir="next" />
      </div>
      {(round || (red && blue)) && (
        <div className="w-full flex flex-wrap justify-center items-center gap-2 text-gray-600 mb-2">
          {round && <span>{round}</span>}
          {red && blue && (
            <span className="inline-flex items-center gap-2 whitespace-nowrap">
              <SidePill color="red" text={red} />
              <span>vs</span>
              <SidePill color="blue" text={blue} />
            </span>
          )}
        </div>
      )}
    </>
  );
};

export default MatchHeader;
