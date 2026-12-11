import React from "react";

import TitleLine from "../../../components/Help/TitleLine";
import MatchTable from "../../../components/MatchTable";
import { playoffMatchGroups } from "../../../components/matchGroups";
import { RP_NAMES } from "../../../constants";
import { EventAlliances, EventData } from "../../../types/data";
import { round } from "../../../utils";
import { BRACKET_WAITING_LINE } from "./playoffState";

const MatchSection = ({
  year,
  quals,
  data,
  alliances = null,
}: {
  year: number;
  quals: boolean;
  data: EventData;
  alliances?: EventAlliances | null;
}) => {
  const matches = data.matches.filter((match) => match.elim === !quals);
  // Playoffs: round headings, and Round 1 pairings before the schedule; null for quals.
  const groups = quals
    ? null
    : playoffMatchGroups(matches, data.playoff_groups, {
        round1: data.round_1_predictions,
        alliances,
        eventKey: data.event.key,
        year: data.event.year,
      });

  const N = matches.filter((match) => match.status === "Completed").length;
  const correctPreds = matches
    .filter((match) => match.status === "Completed")
    .reduce((acc, match) => {
      if (match?.pred?.winner === match?.result?.winner) {
        return acc + 1;
      }
      return acc;
    }, 0);
  const accuracy = round((correctPreds / Math.max(N, 1)) * 100, 1);

  const rp1CorrectPreds = matches
    .filter((match) => !match.elim && match.status === "Completed")
    .reduce((acc, match) => {
      if (match.pred.red_rp_1 > 0.5 === match?.result?.red_rp_1 > 0.5) {
        acc = acc + 1;
      }
      if (match.pred.blue_rp_1 > 0.5 === match?.result?.blue_rp_1 > 0.5) {
        acc = acc + 1;
      }
      return acc;
    }, 0);
  const rp1Accuracy = round((rp1CorrectPreds / (2 * Math.max(N, 1))) * 100, 1);

  const rp2CorrectPreds = matches
    .filter((match) => !match.elim && match.status === "Completed")
    .reduce((acc, match) => {
      if (match?.pred?.red_rp_2 > 0.5 === match?.result?.red_rp_2 > 0.5) {
        acc = acc + 1;
      }
      if (match?.pred?.blue_rp_2 > 0.5 === match?.result?.blue_rp_2 > 0.5) {
        acc = acc + 1;
      }
      return acc;
    }, 0);
  const rp2Accuracy = round((rp2CorrectPreds / (2 * Math.max(N, 1))) * 100, 1);

  const rp3CorrectPreds = matches
    .filter((match) => !match.elim && match.status === "Completed")
    .reduce((acc, match) => {
      if (match?.pred?.red_rp_3 > 0.5 === match?.result?.red_rp_3 > 0.5) {
        acc = acc + 1;
      }
      if (match?.pred?.blue_rp_3 > 0.5 === match?.result?.blue_rp_3 > 0.5) {
        acc = acc + 1;
      }
      return acc;
    }, 0);
  const rp3Accuracy = round((rp3CorrectPreds / (2 * Math.max(N, 1))) * 100, 1);

  return (
    <div className="flex flex-col">
      <div className="w-full mb-4">
        <TitleLine
          title={<span className="text-2xl font-bold">Match Predictions</span>}
          panel={quals ? "event.qual_matches" : "event.playoff_matches"}
        />
      </div>
      <div>Remember, match predictions are just for fun, you control your own destiny!</div>
      {N > 0 && (
        <div>
          <strong>Accuracy: {accuracy}%</strong>
          {quals &&
            year >= 2016 &&
            ` | ${RP_NAMES?.[year]?.[0]} Accuracy: ${rp1Accuracy}% | ${RP_NAMES?.[year]?.[1]} Accuracy: ${rp2Accuracy}%`}
          {quals && year >= 2025 && ` | ${RP_NAMES?.[year]?.[2]} Accuracy: ${rp3Accuracy}%`}
        </div>
      )}
      {groups && groups.length === 0 ? (
        <div className="w-full my-4 text-gray-700" role="status">
          {BRACKET_WAITING_LINE}
        </div>
      ) : (
        <div className="w-full my-4 overflow-x-scroll scrollbar-hide">
          <MatchTable
            year={data.event.year}
            teamNum={null}
            matches={matches}
            groups={groups ?? undefined}
            // Every row of the Qual Matches tab is a qualification match: no heading row.
            showSubHeaders={!quals}
            alliances={alliances}
            shortPlayoffNames
          />
        </div>
      )}
    </div>
  );
};

export default MatchSection;
