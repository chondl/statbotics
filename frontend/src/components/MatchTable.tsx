import React from "react";
import { BsPlayCircle } from "react-icons/bs";

import Link from "next/link";

import { APIMatch } from "../types/api";
import { EventAlliances } from "../types/data";
import { classnames, formatTeamNumber, round } from "../utils";
import {
  AllianceChip,
  LIGHT_BLUE,
  LIGHT_GRAY,
  LIGHT_RED,
  MARKS,
  PhoneMatchHeader,
  PhoneMatchRow,
  WIN_COLORS,
  formatMatchTime,
} from "./PhoneMatchRow";
import { MatchGroup, compLevelGroups } from "./matchGroups";
import { matchLabel } from "./matchNames";
import { toMatchRowData, winPrediction } from "./matchRow";

export type MatchValueColumn = {
  header: string;
  value: (match: APIMatch) => React.ReactNode;
};

// "2026cancmp Playoff Match 4" on the Noteworthy boards; today's "2026cancmp - sf4-1" for
// files written before the round.
const rawMatchTitle = (match: APIMatch) =>
  match.display_name
    ? `${match.event} ${match.display_name}`
    : `${match.event} - ${match.comp_level}${
        match.comp_level === "qm" ? "" : match.set_number + "-"
      }${match.match_number}`;

// Ranking-point dots earned by each side (qualification matches, 2016 on).
const rpDots = (year: number, match: APIMatch) => {
  if (year < 2016 || match.elim || match.status !== "Completed") return { red: 0, blue: 0 };
  const count = (color: string) =>
    [1, 2, 3]
      .filter((i) => i < 3 || year >= 2025)
      .filter((i) => match?.result?.[`${color}_rp_${i}`] > 0.5).length;
  return { red: count("red"), blue: count("blue") };
};

const MatchRow = ({
  year,
  teamNum,
  perspectiveTeam,
  match,
  showVideo,
  rawTitle,
  stacked,
  alliances,
  valueColumn,
}: {
  year: number;
  teamNum: number | null;
  perspectiveTeam: number | null;
  match: APIMatch;
  showVideo: boolean;
  rawTitle: boolean;
  stacked: boolean;
  alliances: EventAlliances | null;
  valueColumn: MatchValueColumn | null;
}) => {
  let alliance = match?.alliances?.red?.team_keys.includes(teamNum) ? "red" : "";
  alliance = match?.alliances?.blue?.team_keys.includes(teamNum) ? "blue" : alliance;
  const win = winPrediction(toMatchRowData(match), perspectiveTeam);

  const Video = () => (
    <div className="w-16 h-full flex justify-center items-center border-r border-b border-gray-300">
      {match.video && match.key && (
        <Link href={`/match/${match.key}`}>
          <BsPlayCircle className="text-blue-600 hover:text-blue-700 cursor-pointer" />
        </Link>
      )}
    </div>
  );

  const titleClass = classnames(
    "h-full flex justify-center items-center text-center leading-tight border-r border-b border-gray-300",
    stacked ? "w-2/9" : "w-1/7",
    rawTitle && "text-xs lg:text-sm"
  );
  const titleText = rawTitle ? rawMatchTitle(match) : matchLabel(match);
  const Title = () =>
    match.key ? (
      <Link
        href={`/match/${match.key}`}
        className={classnames(titleClass, "text-blue-600 hover:text-blue-700 cursor-pointer")}
      >
        {titleText}
      </Link>
    ) : (
      <div className={titleClass}>{titleText}</div>
    );

  const side = (color: "red" | "blue") => (
    <div
      style={{ backgroundColor: color === "red" ? LIGHT_RED : LIGHT_BLUE }}
      className={classnames(
        "flex justify-center items-center",
        stacked ? "w-full h-1/2" : "w-1/2 h-full"
      )}
    >
      <AllianceChip
        chip={color === "red" ? match.red_alliance : match.blue_alliance}
        alliances={alliances}
      />
      {match?.alliances?.[color]?.team_keys?.map((team) => (
        <Link
          href={`/team/${team}/${year}`}
          className={classnames(
            "flex-1 min-w-0",
            match?.result?.winner === color ? "font-bold" : "font-thin",
            team === teamNum ? "underline" : "",
            "text-blue-600 hover:text-blue-700 cursor-pointer"
          )}
          key={`${match.key}-${team}`}
        >
          {formatTeamNumber(team)}
        </Link>
      ))}
    </div>
  );

  const Alliances = () => (
    <div className={stacked ? "w-1/3 flex flex-col" : "w-3/7 flex"}>
      {side("red")}
      {side("blue")}
    </div>
  );

  const Scores = () =>
    match.status === "Completed" ? (
      <>
        <div
          style={{ backgroundColor: LIGHT_RED }}
          className={classnames(
            "h-full flex justify-center items-center",
            stacked ? "w-1/9" : "w-1/14"
          )}
        >
          <span
            className={classnames(
              match?.result?.winner === "red" ? "font-bold" : "font-thin",
              alliance === "red" ? "underline" : ""
            )}
          >
            {match?.result?.red_score}
          </span>
          {year >= 2016 && match?.result?.red_rp_1 > 0.5 && <sup>●</sup>}
          {year >= 2016 && match?.result?.red_rp_2 > 0.5 && <sup>●</sup>}
          {year >= 2025 && match?.result?.red_rp_3 > 0.5 && <sup>●</sup>}
        </div>
        <div
          style={{ backgroundColor: LIGHT_BLUE }}
          className={classnames(
            "h-full flex justify-center items-center",
            stacked ? "w-1/9" : "w-1/14"
          )}
        >
          <span
            className={classnames(
              match?.result?.winner === "blue" ? "font-bold" : "font-thin",
              alliance === "blue" ? "underline" : ""
            )}
          >
            {match?.result?.blue_score}
          </span>
          {year >= 2016 && match?.result?.blue_rp_1 > 0.5 && <sup>●</sup>}
          {year >= 2016 && match?.result?.blue_rp_2 > 0.5 && <sup>●</sup>}
          {year >= 2025 && match?.result?.blue_rp_3 > 0.5 && <sup>●</sup>}
        </div>
      </>
    ) : (
      <div
        className={classnames(
          "flex justify-center items-center text-xs lg:text-base",
          stacked ? "w-2/9" : "w-1/7"
        )}
      >
        {match.predicted_time ? (
          <span className="italic">{formatMatchTime(match.predicted_time)}</span>
        ) : (
          <span className="font-thin">-</span>
        )}
      </div>
    );

  const ScorePreds = () => (
    <>
      <div className={stacked ? "w-1/9 flex flex-col" : "w-1/7 flex"}>
        <div
          className={classnames(
            "border-double border-l-4 border-gray-300 flex justify-center items-center",
            stacked ? "w-full h-1/2" : "w-1/2 h-full"
          )}
          style={{ backgroundColor: LIGHT_RED }}
        >
          <span
            className={classnames(
              match?.pred?.winner === "red" ? "font-bold" : "font-thin",
              alliance === "red" ? "underline" : ""
            )}
          >
            {round(match?.pred?.red_score, 0)}
          </span>
          {year >= 2016 && !match.elim && match?.pred?.red_rp_1 > 0.5 && <sup>●</sup>}
          {year >= 2016 && !match.elim && match?.pred?.red_rp_2 > 0.5 && <sup>●</sup>}
          {year >= 2025 && !match.elim && match?.pred?.red_rp_3 > 0.5 && <sup>●</sup>}
        </div>
        <div
          className={classnames(
            "border-double border-l-4 border-gray-300 flex justify-center items-center",
            stacked ? "w-full h-1/2" : "w-1/2 h-full"
          )}
          style={{ backgroundColor: LIGHT_BLUE }}
        >
          <span
            className={classnames(
              match?.pred?.winner === "blue" ? "font-bold" : "font-thin",
              alliance === "blue" ? "underline" : ""
            )}
          >
            {round(match?.pred?.blue_score, 0)}
          </span>
          {year >= 2016 && !match.elim && match?.pred?.blue_rp_1 > 0.5 && <sup>●</sup>}
          {year >= 2016 && !match.elim && match?.pred?.blue_rp_2 > 0.5 && <sup>●</sup>}
          {year >= 2025 && !match.elim && match?.pred?.blue_rp_3 > 0.5 && <sup>●</sup>}
        </div>
      </div>
      <div className={stacked ? "w-1/9 flex flex-col" : "w-1/7 flex"}>
        <div
          className={classnames(
            "flex justify-center items-center",
            stacked ? "w-full h-1/2" : "w-1/2 h-full border-double border-l-4 border-gray-300 "
          )}
        >
          {win.label}
        </div>
        <div
          style={{ backgroundColor: WIN_COLORS[win.color] }}
          className={classnames(
            "flex justify-center items-center whitespace-nowrap",
            stacked ? "w-full h-1/2" : "w-1/2 h-full"
          )}
        >
          {win.pct}%{win.mark && <span className="ml-0.5">{MARKS[win.mark]}</span>}
        </div>
      </div>
    </>
  );

  return (
    <div className={classnames("w-full flex text-center", stacked ? "h-16" : "h-8")}>
      {showVideo && <Video />}
      <div className="flex-grow flex">
        <Title />
        <Alliances />
        <Scores />
        <ScorePreds />
      </div>
      {valueColumn && (
        <div className="w-24 flex-none flex justify-center items-center border-double border-l-4 border-gray-300">
          {valueColumn.value(match)}
        </div>
      )}
    </div>
  );
};

const GroupHeading = ({ title, tall, phone }: { title: string; tall?: boolean; phone?: boolean }) => (
  <div
    style={{ backgroundColor: LIGHT_GRAY }}
    className={classnames(
      "w-full flex flex-wrap justify-center items-center text-center border-t-2 border-b-2 border-gray-300 px-1.5",
      tall ? "min-h-[64px]" : "min-h-[32px]",
      phone && "text-sm py-1 leading-[18px]"
    )}
  >
    {title}
  </div>
);

const MatchTable = ({
  year,
  teamNum,
  matches,
  showHeaders = true,
  showSubHeaders = true,
  sorted = true,
  showVideo = true,
  rawTitle = false,
  stacked = false,
  myAlliance = true,
  groups,
  alliances = null,
  valueColumn = null,
}: {
  year: number;
  teamNum: number;
  matches: APIMatch[];
  showHeaders?: boolean;
  showSubHeaders?: boolean;
  sorted?: boolean;
  showVideo?: boolean;
  rawTitle?: boolean;
  stacked?: boolean;
  myAlliance?: boolean;
  // Groups made by the caller (round headings, "Playoffs · Alliance 1"); without them
  // matches are grouped by level as today, or not at all when `sorted` is false.
  groups?: MatchGroup[];
  alliances?: EventAlliances | null;
  valueColumn?: MatchValueColumn | null;
}) => {
  const shownGroups: MatchGroup[] = groups
    ? groups
    : sorted
    ? compLevelGroups(matches)
    : [{ key: "all", title: "", matches }];

  if (shownGroups.every((g) => g.matches.length === 0)) {
    return <div className="w-full text-center">Schedule not released yet.</div>;
  }

  const perspectiveTeam = teamNum > 0 && myAlliance ? teamNum : null;
  const withHeadings = showSubHeaders && (!!groups || sorted);

  return (
    <>
      <div className="md:hidden w-full flex flex-col border-2 border-gray-300 text-[13px]">
        {showHeaders && <PhoneMatchHeader valueHeader={valueColumn?.header} />}
        {shownGroups.map((group) => (
          <div key={`phone-${group.key}`}>
            {withHeadings && group.title && <GroupHeading title={group.title} phone />}
            {group.matches.map((match, i) => {
              const row = toMatchRowData(match);
              if (rawTitle) row.name = rawMatchTitle(match);
              return (
                <PhoneMatchRow
                  key={match.key || `${group.key}-${i}`}
                  row={row}
                  perspectiveTeam={perspectiveTeam}
                  alliances={alliances}
                  value={valueColumn ? valueColumn.value(match) : undefined}
                  dots={rpDots(year, match)}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div
        className={classnames(
          "hidden md:flex flex-col border-2 border-gray-300 lg:text-base",
          stacked ? "text-xs md:text-sm min-w-[300px]" : "text-sm min-w-[800px]"
        )}
        key={`match-table-${matches?.[0]?.key ?? ""}`}
      >
        {showHeaders && (
          <div
            style={{ backgroundColor: LIGHT_GRAY }}
            className="w-full h-8 flex text-center items-center"
          >
            {showVideo && <div className="w-16">Video</div>}
            <div className="flex-grow flex">
              {stacked ? (
                <>
                  <div className="w-2/9">Match</div>
                  <div className="w-1/3">Alliances</div>
                  <div className="w-2/9">Time</div>
                  <div className="w-2/9">Preds</div>
                </>
              ) : (
                <>
                  <div className="w-1/7">Match</div>
                  <div className="w-3/14">Red Alliance</div>
                  <div className="w-3/14">Blue Alliance</div>
                  <div className="w-1/7">Scores</div>
                  <div className="w-1/7">Score Preds</div>
                  <div className="w-1/7">Win Pred</div>
                </>
              )}
            </div>
            {valueColumn && <div className="w-24 flex-none">{valueColumn.header}</div>}
          </div>
        )}
        {shownGroups.map((group) => (
          <div key={`section-${group.key}`}>
            {withHeadings && group.title && <GroupHeading title={group.title} tall={stacked} />}
            {group.matches.map((match, i) => (
              <MatchRow
                key={match.key || `${group.key}-${i}`}
                year={year}
                teamNum={teamNum}
                perspectiveTeam={perspectiveTeam}
                match={match}
                showVideo={showVideo}
                rawTitle={rawTitle}
                stacked={stacked}
                alliances={alliances}
                valueColumn={valueColumn}
              />
            ))}
          </div>
        ))}
      </div>
    </>
  );
};

export default MatchTable;
