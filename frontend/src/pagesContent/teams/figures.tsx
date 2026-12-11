import React from "react";

import YearLineChart from "../../components/Figures/YearLine";
import TitleLine from "../../components/Help/TitleLine";
import { TeamYearsData } from "../../types/data";

const FigureSection = ({ year, data }: { year: number; data: TeamYearsData }) => {
  const lineData = data.team_years
    .map((teamYear) => ({
      value: teamYear.team,
      label: `${teamYear.team} | ${teamYear.name}`,
    }))
    .sort((a, b) => a.value - b.value);

  return (
    <div className="w-full h-auto flex flex-col justify-center items-center px-2">
      <div className="w-full mb-4">
        <TitleLine
          title={<span className="text-2xl font-bold">Team EPA Over Time</span>}
          panel="teams.figures"
        />
      </div>
      <YearLineChart year={year} teamYears={data.team_years} teams={lineData} />
    </div>
  );
};

export default FigureSection;
