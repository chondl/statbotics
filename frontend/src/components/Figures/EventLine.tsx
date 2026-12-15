"use client";

import React, { useState } from "react";
import { GiPodium } from "react-icons/gi";
import Select from "react-select";

import { Fetched } from "../../api/core/fetched";
import { getTeamEventTeamMatches } from "../../api/event";
import { APITeamEvent, APITeamMatch } from "../../types/api";
import DataStatus from "../DataStatus";
import { classnames, formatTeamNumber, log, round } from "../../utils";
import { multiSelectStyles } from "../multiSelect";
import LineChart from "./Line";
import { getYAxisOptions } from "./shared";

const EventLineChart = ({
  eventId,
  year,
  teamEvents,
  teams,
}: {
  eventId: string;
  year: number;
  teamEvents: APITeamEvent[];
  teams: any;
}) => {
  const yAxisOptions = getYAxisOptions(year);
  const [yAxis, setYAxis] = useState(yAxisOptions[0]);
  const [selectedTeams, setSelectedTeams] = useState<any>([]);
  const [allData, setAllData] = useState<{ [key: number]: APITeamMatch[] }>({});
  // The event file could not be read: the status line above the chart (F6.1).
  const [missing, setMissing] = useState<Fetched<unknown> | null>(null);

  // FUNCTIONS

  const fetchData = async (teamNum: number) => {
    const result = await getTeamEventTeamMatches(teamNum, eventId);
    setMissing(result.status === "missing" ? result : null);
    // not_found (no such event): nothing is drawn for the team.
    const data = result.status === "ok" ? result.data : null;
    if (data === null) return null;

    const sortedData = data
      .filter((teamMatch: any) => !teamMatch.elim && teamMatch.status === "Completed")
      .sort((a: any, b: any) => a.time - b.time);

    return sortedData;
  };

  const addTeam = async (selected) => {
    if (selected.length > selectedTeams.length) {
      const team = selected[selected.length - 1].value;
      if (!allData[team]) {
        const newData = await fetchData(team);
        if (newData) setAllData({ ...allData, [team]: newData });
      }
    }
    setSelectedTeams(selected);
  };

  const addManyTeams = async (_newTeams) => {
    const newTeams = _newTeams;
    setSelectedTeams([...newTeams]);
    let allDataCopy = {};
    for (const team of newTeams) {
      const newData = await fetchData(team.value);
      if (newData) allDataCopy = { ...allDataCopy, [team.value]: newData };
    }
    setAllData(allDataCopy);
  };

  // VARIABLES

  const topTeams = teamEvents
    .sort((a, b) => yAxis.yearAccessor(b) - yAxis.yearAccessor(a))
    .slice(0, 3)
    .map((team) => ({
      value: team.team,
      label: `${formatTeamNumber(team.team)} | ${team.team_name}`,
    }));

  const selectedTeamNums: number[] = selectedTeams.map((team: any) => team.value);

  const lineData: any[] = selectedTeamNums
    .filter((teamNum) => allData[teamNum])
    .map((teamNum) => {
      let teamData = {
        id: formatTeamNumber(teamNum),
        data: allData[teamNum].map((teamMatch: any, i: number) => ({
          x: i,
          label: allData[teamNum][i - 1]?.match || "Start",
          y: yAxis.matchAccessor(teamMatch),
        })),
      };

      if (teamData.data.length > 0) {
        const lastMatch = allData[teamNum].length;
        const lastEPA = yAxis.yearAccessor(
          teamEvents[teamEvents.findIndex((team) => team.team === teamNum)]
        );
        teamData.data.push({ x: lastMatch, label: "End", y: lastEPA });
      }

      return teamData;
    });

  // RENDER
  const TeamSelect = ({ className }) => (
    <Select
      isMulti
      instanceId={"team-select"}
      className={classnames("flex-grow text-sm mr-2", className)}
      styles={multiSelectStyles((value) => {
        let index = 0;
        if (selectedTeams.length > 0) {
          index = selectedTeams.findIndex((team) => team?.value === value);
        }
        return index;
      })}
      options={teams}
      onChange={addTeam}
      value={selectedTeams}
    />
  );

  return (
    <div className="w-full flex flex-col">
      <div className="md:w-4/5 mx-auto flex flex-row justify-center mb-4">
        <Select
          instanceId={"y-axis-select"}
          className="flex-shrink-0 w-36 h-10 text-sm mr-2"
          styles={{
            menu: (provided) => ({ ...provided, zIndex: 9999 }),
          }}
          options={yAxisOptions}
          onChange={(e: any) => setYAxis(e)}
          value={yAxis}
        />
        <TeamSelect className="hidden md:inline-block" />
        <div className="tooltip" data-tip="Show Top 3 Teams">
          <GiPodium className="hover_icon ml-2" onClick={() => addManyTeams(topTeams)} />
        </div>
      </div>

      <div className="md:hidden w-4/5 mx-auto flex flex-row justify-center">
        <TeamSelect className="" />
      </div>
      <DataStatus result={missing} />
      <div className="flex">
        <LineChart data={lineData} xAxis="Match" yAxis={yAxis.label} />
      </div>
    </div>
  );
};

export default EventLineChart;
