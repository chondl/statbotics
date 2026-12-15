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
  PhoneMatchHeader,
  PhoneMatchRow,
  WIN_COLORS,
  formatMatchTime,
} from "./PhoneMatchRow";
import { MatchGroup, compLevelGroups } from "./matchGroups";
import { matchLabel, matchLabelInPlayoffs } from "./matchNames";
import { dotSlotWidth, toMatchRowData, winPrediction, winTitle } from "./matchRow";

export type MatchValueColumn = {
  header: string;
  value: (match: APIMatch) => React.ReactNode;
};

// "2026cancmp Playoff Match 4" on the Records match boards.
const rawMatchTitle = (match: APIMatch) => `${match.event} ${match.display_name}`;

// Column shares of the table's flexible part in the computer layout, in percent: the
// Match column, one alliance, and one cell of each of Scores, Score Preds and Win Pred
// (two cells each). They are set so that at the table's narrowest (800 px, with the team
// page's EPA change column) a bold four-digit score with three dots fits its cell, Score
// Preds' double border included, and three five-digit team numbers with an alliance chip
// stay apart. A table whose Match cell also names the event keeps a wider Match column.
type Shares = { match: number; side: number; score: number; pred: number; win: number };
const SHARES: Shares = { match: 10, side: 23.5, score: 7.2, pred: 7.9, win: 6.4 };
const SHARES_WITH_EVENT: Shares = {
  match: 100 / 7,
  side: 300 / 14,
  score: 100 / 14,
  pred: 100 / 14,
  win: 100 / 14,
};
const pct = (n: number) => ({ width: `${n}%` });

// The computer table is the container its text size follows: 14 px, and 16 px only when
// the table itself is wide enough for that size, whatever the window's width (the team
// page's table is at its narrowest in windows from 800 to past 1100 px wide).
const WIDE_TEXT = "[@container(min-width:880px)]:text-base";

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
  showChips,
  shortPlayoffNames,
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
  showChips: boolean;
  shortPlayoffNames: boolean;
}) => {
  const shares = rawTitle ? SHARES_WITH_EVENT : SHARES;
  let alliance = match?.alliances?.red?.team_keys.includes(teamNum) ? "red" : "";
  alliance = match?.alliances?.blue?.team_keys.includes(teamNum) ? "blue" : alliance;
  const win = winPrediction(toMatchRowData(match), perspectiveTeam);

  const Video = () => (
    <div className="w-12 flex-none h-full flex justify-center items-center border-r border-b border-gray-300">
      {match.video && match.key && (
        <Link href={`/match/${match.key}`}>
          <BsPlayCircle className="text-blue-600 hover:text-blue-700 cursor-pointer" />
        </Link>
      )}
    </div>
  );

  const titleClass = classnames(
    "h-full flex justify-center items-center text-center leading-tight border-r border-b border-gray-300",
    stacked && "w-2/9",
    rawTitle && "text-xs lg:text-sm"
  );
  const titleStyle = stacked ? undefined : pct(shares.match);
  const titleText = rawTitle
    ? rawMatchTitle(match)
    : shortPlayoffNames
    ? matchLabelInPlayoffs(match)
    : matchLabel(match);
  const Title = () =>
    match.key ? (
      <Link
        href={`/match/${match.key}`}
        className={classnames(titleClass, "text-blue-600 hover:text-blue-700 cursor-pointer")}
        style={titleStyle}
      >
        {titleText}
      </Link>
    ) : (
      <div className={titleClass} style={titleStyle}>
        {titleText}
      </div>
    );

  const side = (color: "red" | "blue") => (
    <div
      style={{ backgroundColor: color === "red" ? LIGHT_RED : LIGHT_BLUE }}
      className={classnames(
        "flex justify-center items-center",
        stacked ? "w-full h-1/2" : "w-1/2 h-full"
      )}
    >
      {showChips && (
        <AllianceChip
          chip={color === "red" ? match.red_alliance : match.blue_alliance}
          alliances={alliances}
        />
      )}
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
    <div
      className={stacked ? "w-1/3 flex flex-col" : "flex"}
      style={stacked ? undefined : pct(2 * shares.side)}
    >
      {side("red")}
      {side("blue")}
    </div>
  );

  // A score with its ranking point dots. In the computer layout of a season with dots the
  // number ends on a fixed line and the dots sit in a slot of fixed width to its right, so
  // a column of scores lines up on the last digit; otherwise the dots follow the number.
  const slot = stacked ? 0 : dotSlotWidth(year);
  const scoreCell = (
    color: "red" | "blue",
    value: React.ReactNode,
    bold: boolean,
    dots: number,
    className: string,
    style?: React.CSSProperties
  ) => (
    <div
      style={{
        backgroundColor: color === "red" ? LIGHT_RED : LIGHT_BLUE,
        fontVariantNumeric: "tabular-nums",
        ...style,
      }}
      className={classnames(
        "flex items-center",
        slot > 0 ? "justify-end pr-0.5" : "justify-center",
        className
      )}
    >
      <span className={classnames(bold ? "font-bold" : "font-thin", alliance === color ? "underline" : "")}>
        {value}
      </span>
      {slot > 0 ? (
        <span
          className="flex-none self-start text-left"
          style={{ width: slot, fontSize: 9, lineHeight: "18px", letterSpacing: -1 }}
        >
          {"●".repeat(dots)}
        </span>
      ) : (
        Array.from({ length: dots }, (_, i) => <sup key={i}>●</sup>)
      )}
    </div>
  );

  const actualDots = rpDots(year, match);
  const predDots = (color: "red" | "blue") =>
    year < 2016 || match.elim
      ? 0
      : [1, 2, 3]
          .filter((i) => i < 3 || year >= 2025)
          .filter((i) => match?.pred?.[`${color}_rp_${i}`] > 0.5).length;

  const Scores = () =>
    match.status === "Completed" ? (
      <>
        {(["red", "blue"] as const).map((color) => (
          <React.Fragment key={color}>
            {scoreCell(
              color,
              match?.result?.[`${color}_score`],
              match?.result?.winner === color,
              actualDots[color],
              classnames("h-full", stacked && "w-1/9"),
              stacked ? undefined : pct(shares.score)
            )}
          </React.Fragment>
        ))}
      </>
    ) : (
      <div
        className={classnames(
          "flex justify-center items-center text-xs",
          !stacked && WIDE_TEXT,
          stacked && "lg:text-base",
          stacked && "w-2/9"
        )}
        style={stacked ? undefined : pct(2 * shares.score)}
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
      <div
        className={stacked ? "w-1/9 flex flex-col" : "flex"}
        style={stacked ? undefined : pct(2 * shares.pred)}
      >
        {(["red", "blue"] as const).map((color) => (
          <React.Fragment key={color}>
            {scoreCell(
              color,
              round(match?.pred?.[`${color}_score`], 0),
              match?.pred?.winner === color,
              predDots(color),
              classnames(
                "border-double border-l-4 border-gray-300",
                stacked ? "w-full h-1/2" : "w-1/2 h-full"
              )
            )}
          </React.Fragment>
        ))}
      </div>
      <div
        className={stacked ? "w-1/9 flex flex-col" : "flex"}
        style={stacked ? undefined : pct(2 * shares.win)}
      >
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
          title={winTitle(win)}
          aria-label={winTitle(win)}
          className={classnames(
            "flex justify-center items-center whitespace-nowrap",
            stacked ? "w-full h-1/2" : "w-1/2 h-full"
          )}
        >
          {win.pct}%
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
        <div className="w-16 flex-none flex justify-end items-center pr-3">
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
  showChips = true,
  shortPlayoffNames = false,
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
  // False where rows come from many events (the Records match boards, Upcoming): a chip there names an
  // alliance out of its event and pushes only some rows' team numbers sideways.
  showChips?: boolean;
  // True where the words around the table already say playoff: "Match 12".
  shortPlayoffNames?: boolean;
}) => {
  const shares = rawTitle ? SHARES_WITH_EVENT : SHARES;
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
              else if (shortPlayoffNames) row.name = matchLabelInPlayoffs(match);
              return (
                <PhoneMatchRow
                  key={match.key || `${group.key}-${i}`}
                  row={row}
                  perspectiveTeam={perspectiveTeam}
                  alliances={alliances}
                  value={valueColumn ? valueColumn.value(match) : undefined}
                  dots={rpDots(year, match)}
                  showChips={showChips}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div
        className={classnames(
          "hidden md:flex flex-col border-2 border-gray-300",
          stacked
            ? "text-xs md:text-sm lg:text-base min-w-[300px]"
            : "text-sm min-w-[800px] [container-type:inline-size]"
        )}
        key={`match-table-${matches?.[0]?.key ?? ""}`}
      >
        {showHeaders && (
          <div
            style={{ backgroundColor: LIGHT_GRAY }}
            className={classnames("w-full h-8 flex text-center items-center", !stacked && WIDE_TEXT)}
          >
            {showVideo && <div className="w-12 flex-none" />}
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
                  <div style={pct(shares.match)}>Match</div>
                  <div style={pct(shares.side)}>Red Alliance</div>
                  <div style={pct(shares.side)}>Blue Alliance</div>
                  <div style={pct(2 * shares.score)}>Scores</div>
                  <div style={pct(2 * shares.pred)}>Score Preds</div>
                  <div style={pct(2 * shares.win)}>Win Pred</div>
                </>
              )}
            </div>
            {valueColumn && <div className="w-16 flex-none text-right pr-3">{valueColumn.header}</div>}
          </div>
        )}
        {shownGroups.map((group) => (
          <div key={`section-${group.key}`} className={stacked ? undefined : WIDE_TEXT}>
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
                showChips={showChips}
                shortPlayoffNames={shortPlayoffNames}
              />
            ))}
          </div>
        ))}
      </div>
    </>
  );
};

export default MatchTable;
