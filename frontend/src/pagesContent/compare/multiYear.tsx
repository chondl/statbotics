"use client";

import React, { useState } from "react";
import { createFilter } from "react-select";
import WindowedSelect from "react-windowed-select";

import { Fetched } from "../../api/core/fetched";
import { getTeamWithFigures } from "../../api/teamFigures";
import DataStatus from "../../components/DataStatus";
import LineChart from "../../components/Figures/Line";
import { TeamSearchOption } from "../../components/TeamSearchOption";
import { multiSelectStyles } from "../../components/multiSelect";
import { CURR_YEAR } from "../../constants";
import { ShortTeam } from "../../types/data";
import { round } from "../../utils";

const MultiYear = ({ teams }: { teams: ShortTeam[] }) => {
  const [selectedTeams, setSelectedTeams] = useState<any>([]);
  const [allData, setAllData] = useState<{ [key: number]: any[] }>({});

  const teamOptions = teams?.map((team) => ({
    value: team.team,
    label: `${team.team} | ${team.name}`,
  }));

  // Each team whose file or current-season row could not be read, with the read's own result
  // (the team figures part's path when the row is what failed). The status line shows while
  // such a team is selected: a later read of it that succeeds, or its removal, clears it.
  const [failures, setFailures] = useState<{ [team: number]: Fetched<unknown> }>({});

  // The team's seasons, the current one's row from its team figures part.
  const fetchData = async (teamNum: number) => {
    const result = await getTeamWithFigures(teamNum);
    if (result.status !== "ok") return result;

    const sortedData: any[] = result.data.team_years
      .filter((x) => x.year <= CURR_YEAR)
      .sort((a: any, b: any) => a.year - b.year);

    return { status: "ok" as const, data: sortedData };
  };

  const addTeam = async (selected) => {
    if (selected.length > selectedTeams.length) {
      const team = selected[selected.length - 1].value;
      if (!allData[team]) {
        const result = await fetchData(team);
        if (result.status !== "ok") {
          setFailures((prev) => ({ ...prev, [team]: result }));
        } else {
          // Two teams added before the first read answers both keep their data.
          setAllData((prev) => ({ ...prev, [team]: result.data }));
          setFailures((prev) => {
            const rest = { ...prev };
            delete rest[team];
            return rest;
          });
        }
      }
    }
    setSelectedTeams(selected);
  };

  const selectedTeamNums = selectedTeams.map((x) => x.value);
  // The status line of the first selected team whose read failed; none while every selected
  // team's read succeeded.
  const failedTeam = selectedTeamNums.find((n) => failures[n] !== undefined);
  const failed = failedTeam === undefined ? null : failures[failedTeam];

  let xSamples = selectedTeamNums
    .filter((teamNum) => allData[teamNum])
    .map((teamNum) => allData[teamNum]?.map((x) => x.year) || [])
    .flat();

  if (xSamples.length === 0) {
    xSamples = [2002, CURR_YEAR];
  }

  let ySamples = selectedTeamNums
    .filter((teamNum) => allData[teamNum])
    .map((teamNum) => allData[teamNum]?.map((x) => x.norm_epa || x.unitless_epa) || [])
    .flat();

  if (ySamples.length === 0) {
    ySamples = [1200, 2200];
  }

  const xMin = Math.min(...xSamples);
  const xMax = Math.max(...xSamples);
  let roundedYMin = Math.floor(Math.min(...ySamples) / 50) * 50;
  roundedYMin = Math.min(1400, Math.max(roundedYMin - 50, 1200));
  let roundedYMax = Math.ceil(Math.max(...ySamples) / 50) * 50;
  roundedYMax = Math.min(roundedYMax + 50, 2200);

  let lineData: any[] = selectedTeamNums
    .filter((teamNum) => allData[teamNum])
    .map((teamNum) => ({
      id: teamNum,
      data:
        allData[teamNum]?.map((x) => ({
          x: x.year,
          y: round(x.norm_epa || x.unitless_epa, 0),
          label: x.year.toString(),
        })) || [],
    }));

  lineData.unshift({
    id: "Baseline",
    data: [
      { x: xMin, y: 1500, label: xMin.toString() },
      { x: xMax, y: 1500, label: xMax.toString() },
    ],
  });

  return (
    <div className="w-full h-full flex-grow flex flex-col md:pb-4 md:px-4">
      <div className="md:w-4/5 mx-auto flex flex-row justify-center mb-4">
        <WindowedSelect
          isMulti
          instanceId={"team-select"}
          className={"flex-grow text-sm mr-2"}
          styles={multiSelectStyles((value) => {
            let index = 0;
            if (selectedTeams.length > 0) {
              index = selectedTeams.findIndex((x) => x?.value === value);
            }
            return index + 1;
          })}
          options={teamOptions || []}
          onChange={addTeam}
          value={selectedTeams}
          filterOption={createFilter({ ignoreAccents: false })}
          windowThreshold={100}
          components={{ Option: TeamSearchOption }}
        />
      </div>
      <DataStatus result={failed} />
      <div className="flex">
        <LineChart
          data={lineData}
          xAxis="Year"
          yAxis="Normalized EPA"
          xMin={xMin}
          xMax={xMax}
          yMin={roundedYMin}
          yMax={roundedYMax}
        />
      </div>
    </div>
  );
};

export default MultiYear;
