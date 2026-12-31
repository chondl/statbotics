import React from "react";

import Link from "next/link";

import { EpaChangeValue } from "../../../components/EpaChangeValue";
import { epaChange } from "../../../components/epaChange";
import { chipTitle } from "../../../components/matchNames";
import { EventAlliances, MatchData } from "../../../types/data";
import { classnames, formatTeamNumber } from "../../../utils";

const DASH = "–";
const fmt = (v: number | null | undefined) => (typeof v === "number" ? v.toFixed(1) : DASH);

// The six teams' EPA before and after the match, and the change (spec item 8): one table per
// alliance, red then blue. No lead-in sentence; the match page's help panel explains it.
const EpaChangeSection = ({
  data,
  alliances,
}: {
  data: MatchData;
  alliances: EventAlliances | null | undefined;
}) => {
  const match = data.match;
  const played = match.status === "Completed";
  const year = data.year.year;

  const table = (color: "red" | "blue") => {
    const teams = match.alliances?.[color]?.team_keys ?? [];
    const chip = color === "red" ? match.red_alliance : match.blue_alliance;
    const mine = color === "red" ? match.result?.red_score : match.result?.blue_score;
    const theirs = color === "red" ? match.result?.blue_score : match.result?.red_score;
    const outcome =
      match.result?.winner === color ? "won" : match.result?.winner === "tie" ? "tied" : "lost";
    const caption = [
      `${color === "red" ? "Red" : "Blue"}${chip ? `: ${chipTitle(chip, alliances)}` : ""}`,
      played ? `${outcome} ${mine}-${theirs}` : null,
    ]
      .filter(Boolean)
      .join(", ");
    return (
      <table className="border-collapse text-base w-full md:w-auto md:min-w-[300px]" key={color}>
        <caption className="text-sm text-gray-600 pb-1">{caption}</caption>
        <thead>
          <tr className="text-sm border-b-2 border-gray-800">
            <th className="px-1.5 md:px-3 py-1.5">Team</th>
            <th className="px-1.5 md:px-3 py-1.5">Before</th>
            <th className="px-1.5 md:px-3 py-1.5">After</th>
            <th className="px-1.5 md:px-3 py-1.5">Change</th>
          </tr>
        </thead>
        <tbody>
          {teams.map((team) => {
            const tm = data.team_matches?.find((t) => t.team === team && t.match === match.key);
            return (
              <tr key={team} className="h-10 text-center" style={{ fontVariantNumeric: "tabular-nums" }}>
                <td
                  className="px-1.5 md:px-3"
                  style={{ backgroundColor: color === "red" ? "var(--light-red)" : "var(--light-blue)" }}
                >
                  <Link href={`/team/${team}/${year}`} className="text_link">
                    {formatTeamNumber(team)}
                  </Link>
                </td>
                <td className="px-1.5 md:px-3">{fmt(tm?.epa)}</td>
                <td className="px-1.5 md:px-3">{played ? fmt(tm?.post_epa) : DASH}</td>
                <td className="px-1.5 md:px-3">
                  <EpaChangeValue change={epaChange(tm)} />
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    );
  };

  return (
    <div className="w-full flex flex-col items-center">
      <p className="text-2xl lg:text-3xl mt-8 mb-4">EPA Change</p>
      <div className={classnames("w-full flex flex-wrap justify-center gap-4 md:gap-8")}>
        {table("red")}
        {table("blue")}
      </div>
    </div>
  );
};

export default EpaChangeSection;
