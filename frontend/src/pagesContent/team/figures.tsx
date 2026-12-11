import React from "react";

import TeamLineChart from "../../components/Figures/TeamLine";
import TitleLine from "../../components/Help/TitleLine";
import { APITeamMatch, APITeamYear } from "../../types/api";

const FigureSection = ({
  teamNum,
  year,
  teamYear,
  matches,
}: {
  teamNum: number;
  year: number;
  teamYear: APITeamYear;
  matches: APITeamMatch[];
}) => {
  // Offseason matches carry per-event sandbox EPA, which is not on the same
  // scale as the season line -- plotting it would imply a rating change that
  // never happened.
  const seasonMatches = matches.filter((match) => !match.offseason);

  return (
    <div className="w-full h-auto flex flex-col justify-center items-center px-2">
      <div className="w-full mb-4"><TitleLine title={<span className="text-2xl font-bold">EPA Over Time</span>} panel="team.figures" /></div>
      <TeamLineChart teamNum={teamNum} year={year} teamYear={teamYear} data={seasonMatches} />
    </div>
  );
};

export default FigureSection;
