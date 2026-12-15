import React, { useEffect, useState } from "react";

import Image from "next/image";
import Link from "next/link";

import { EpaChangeSpan, EpaChangeValue } from "../../components/EpaChangeValue";
import MatchTable, { MatchValueColumn } from "../../components/MatchTable";
import { caHalfLabel } from "../../components/caHalf";
import { epaChangeFor, eventEpaLine } from "../../components/epaChange";
import { canadaOptions, districtOptions, usaOptions } from "../../components/filterConstants";
import { teamMatchGroups } from "../../components/matchGroups";
import { chipTitle } from "../../components/matchNames";
import { hasSeasonRecord } from "../../components/matchRow";
import { CURR_YEAR, Category10Colors } from "../../constants";
import { APIMatch, APITeamEvent } from "../../types/api";
import { TeamYearData } from "../../types/data";
import { classnames, getMediaUrl } from "../../utils";
import { teamPhotoLayout } from "./photoLayout";

// The robot photo, scaled to fit its 300 by 250 box, never cropped. A picture that fails to
// load is taken away (`onFailed`), so no broken-image mark or alt text is shown.
const RobotPhoto = ({ address, onFailed }: { address: string; onFailed: () => void }) => (
  <Image src={address} alt="" fill className="object-contain" unoptimized onError={onFailed} />
);

const epaCard = (epa: string, label: string, bg: string) => {
  if (!epa || !label || !bg) {
    return null;
  }

  return (
    <span style={{ backgroundColor: bg }} className="px-2 py-1 rounded text-gray-50 text-sm m-1">
      {label}: <strong>{epa}</strong>
    </span>
  );
};

const rankCard = (rank: number, count: number, label: string, filter: string) => {
  if (!rank || !count || !label) {
    return null;
  }

  return (
    <Link
      href={`/teams${filter}`}
      style={{ backgroundColor: Category10Colors[0] }}
      className="w-32 h-auto p-2 flex flex-col justify-center items-center text-center rounded-lg"
    >
      <div className="text-2xl font-bold text-white">{rank}</div>
      <div className="text-xs md:text-sm text-white">{label}</div>
      <div className="text-xs text-white">out of {count}</div>
    </Link>
  );
};

// The playoff heading's alliance: the team event's alliance name ("Alliance 1", "Daly"), else
// the name of the chip on the team's side of its first playoff match.
const playoffAllianceName = (event: APITeamEvent, eventMatches: APIMatch[], team: number) => {
  if (event?.record?.elim?.alliance) return event.record.elim.alliance;
  const first = eventMatches.find((m) => m.elim);
  if (!first) return null;
  const chip = first.alliances.red.team_keys.includes(team)
    ? first.red_alliance
    : first.blue_alliance;
  return chip ? chipTitle(chip, null) : null;
};

const OverviewSection = ({ teamYearData }: { teamYearData: TeamYearData | undefined }) => {
  const [alliance, setAlliance] = useState<boolean>(true);
  const [media, setMedia] = useState<string | null>(null);
  // The address whose picture failed to load.
  const [failedMedia, setFailedMedia] = useState<string | null>(null);

  const teamNum = teamYearData?.team_year?.team;
  const teamName = teamYearData?.team_year?.name;
  const teamState = teamYearData?.team_year?.state;
  const teamDistrict = teamYearData?.team_year?.district;
  const teamCountry = teamYearData?.team_year?.country;

  useEffect(() => {
    if (teamYearData?.team_year) {
      getMediaUrl(teamNum, teamYearData.year.year).then((data) => setMedia(data));
    }
  }, [teamNum, teamYearData]);

  if (!teamYearData) {
    return (
      <div className="w-full h-auto flex flex-col justify-center items-center px-2">Loading...</div>
    );
  }

  const year = teamYearData.year;
  const teamYear = teamYearData?.team_year;
  const teamEvents = teamYearData?.team_events || [];
  const matches = teamYearData?.matches || [];
  const teamMatches = teamYearData?.team_matches || [];

  // EPA Change for each match (spec item 8): a dash for an unplayed match or an unrated robot.
  const epaChangeColumn: MatchValueColumn = {
    header: "ΔEPA",
    value: (match) => <EpaChangeValue change={epaChangeFor(teamMatches, teamNum, match.key)} />,
  };

  // EventType.OFFSEASON serializes to "offseason". Key off the type, never the
  // week -- week 9 is an ingestion convention that could drift.
  //
  // Hold the line until two days before the event starts. Before that the EPA
  // shown is just the team's frozen season rating, so the line would state a
  // number that carries no information about an event nobody has played yet.
  const TWO_DAYS_SEC = 2 * 24 * 60 * 60;
  const nowSec = Date.now() / 1000;
  const offseasonEvents = teamEvents.filter(
    (event) => event.type === "offseason" && nowSec >= event.time - TWO_DAYS_SEC
  );

  if (year.year !== CURR_YEAR && matches.length === 0) {
    return (
      <div className="w-full h-auto flex flex-col justify-center items-center px-2">
        No matches played.
      </div>
    );
  }

  let state = teamState;
  usaOptions.forEach((option) => {
    if (option.value === teamState) {
      state = option.label;
    }
  });

  canadaOptions.forEach((option) => {
    if (option.value === teamState) {
      state = option.label;
    }
  });

  let district: any = teamDistrict;
  districtOptions.forEach((option) => {
    if (option.value === teamDistrict) {
      district = option.label;
    }
  });

  if (
    [
      "California",
      "Indiana",
      "Israel",
      "Michigan",
      "North Carolina",
      "Ontario",
      "South Carolina",
      "Texas",
      "Wisconsin",
      "Regionals",
    ].includes(district)
  ) {
    district = undefined;
  }

  // Both width classes are laid out and CSS shows the one that applies (lg is 1024 px), so a
  // resize moves nothing. The match sections are drawn in this same render, above the end box.
  const photo = { address: media, failed: media !== null && failedMedia === media };
  const wideLayout = teamPhotoLayout("wide", photo, true);
  const narrowLayout = teamPhotoLayout("narrow", photo, true);
  const onPhotoFailed = () => setFailedMedia(media);

  return (
    <div className="w-full h-auto flex flex-col justify-center items-center px-2">
      <div className="w-full flex flex-wrap lg:flex-nowrap">
        <div className="w-full lg:w-auto lg:flex-grow lg:min-w-0">
          {hasSeasonRecord(teamYear?.record) && (
            <div className="w-full mb-4">
              Team {teamNum} ({teamName}) had a record of{" "}
              <strong>
                {teamYear?.record?.wins}-{teamYear?.record?.losses}-{teamYear?.record?.ties}
              </strong>{" "}
              in {year.year}.
            </div>
          )}
          <div className="w-full mb-8 lg:mb-12 flex flex-wrap items-center">
            EPA Breakdown:
            {year.year >= 2016 ? (
              <>
                {epaCard(
                  teamYear?.epa?.breakdown?.auto_points?.toFixed(1),
                  "Auto",
                  Category10Colors[0]
                )}
                {epaCard(
                  teamYear?.epa?.breakdown?.teleop_points?.toFixed(1),
                  "Teleop",
                  Category10Colors[1]
                )}
                {epaCard(
                  teamYear?.epa?.breakdown?.endgame_points?.toFixed(1),
                  "Endgame",
                  Category10Colors[2]
                )}
                {epaCard(
                  teamYear?.epa?.breakdown?.total_points?.toFixed(1),
                  "Total",
                  Category10Colors[3]
                )}
              </>
            ) : (
              epaCard(
                teamYear?.epa?.breakdown?.total_points?.toFixed(1),
                "Total",
                Category10Colors[0]
              )
            )}
          </div>
          <div
            data-overview="ranks"
            className="w-full mb-8 lg:mb-12 flex justify-center gap-2 md:gap-4"
          >
            {rankCard(
              teamYear?.epa?.ranks?.total?.rank,
              teamYear?.epa?.ranks?.total?.team_count,
              "Worldwide",
              ""
            )}
            {rankCard(
              teamYear?.epa?.ranks?.country?.rank,
              teamYear?.epa?.ranks?.country?.team_count,
              teamCountry,
              `?country=${teamCountry}`
            )}
            {rankCard(
              teamYear?.epa?.ranks?.district?.rank,
              teamYear?.epa?.ranks?.district?.team_count,
              district,
              `?district=${teamDistrict}`
            )}
            {rankCard(
              teamYear?.epa?.ranks?.state?.rank,
              teamYear?.epa?.ranks?.state?.team_count,
              state,
              `?state=${teamState}`
            )}
            {rankCard(
              teamYear?.epa?.ranks?.ca_half?.rank,
              teamYear?.epa?.ranks?.ca_half?.team_count,
              caHalfLabel(teamYear?.ca_half),
              `?district=${teamYear?.ca_half}`
            )}
          </div>
        </div>
        {wideLayout.box === "top" && (
          <div
            data-overview="photo-top"
            className="hidden lg:block flex-shrink-0 h-[250px] w-[300px] ml-8 mb-4 relative bg-white"
          >
            {wideLayout.picture && media && <RobotPhoto address={media} onFailed={onPhotoFailed} />}
          </div>
        )}
      </div>
      {offseasonEvents.length > 0 && (
        <div data-overview="offseason" className="w-full mb-4 text-sm">
          {offseasonEvents.map((event) => (
            <div key={event.event}>
              Offseason:{" "}
              <Link href={`/event/${event.event}`} className="text_link">
                {event.event_name}
              </Link>{" "}
              — EPA <strong>{event?.epa?.breakdown?.total_points?.toFixed(1)}</strong>{" "}
              <span className="text-gray-500">(does not affect season EPA)</span>
            </div>
          ))}
        </div>
      )}
      <div data-overview="divider" className="w-full h-1 bg-gray-300" />
      <div
        className={classnames(
          "w-full my-4 flex-wrap justify-center items-center",
          matches.length > 0 ? "flex" : "hidden"
        )}
      >
        <strong className="mr-2">Perspective: </strong>
        <div
          className="mr-4 flex items-center hover:bg-blue-50 p-1 rounded cursor-pointer"
          onClick={() => setAlliance(true)}
        >
          <input
            type="radio"
            className="radio-sm mr-1 cursor-pointer"
            checked={alliance}
            onChange={() => {}}
          />
          <span>Team (Green = Team Won Match)</span>
        </div>
        <div
          className="flex items-center hover:bg-blue-50 p-1 rounded cursor-pointer"
          onClick={() => setAlliance(false)}
        >
          <input
            type="radio"
            className="radio-sm mr-1 cursor-pointer"
            checked={!alliance}
            onChange={() => {}}
          />
          <span>Predicted Winner (Green = Correct Prediction)</span>
        </div>
      </div>
      {teamEvents.map((event) => {
        const eventMatches = matches
          .filter((match) => match.event === event.event)
          .sort((a, b) => a.time - b.time);
        const epaLine = eventEpaLine(event);
        const groups = teamMatchGroups(
          eventMatches,
          playoffAllianceName(event, eventMatches, teamNum)
        );
        return (
          <div key={event.event} className="w-full my-4 flex flex-wrap">
            <div className="w-full lg:w-1/4 h-full flex flex-col">
              <div className="flex flex-col mb-2">
                <Link href={`/event/${event.event}`} className="text_link text-xl">
                  {event.event_name}
                </Link>
                Week {event.week}
              </div>
              <div className="flex flex-col mb-2">
                {event?.record?.qual?.rank > 0 && event?.record?.qual?.num_teams > 0 && (
                  <div>
                    Rank:{" "}
                    <strong>
                      {event?.record?.qual?.rank} of {event?.record?.qual?.num_teams}
                    </strong>
                  </div>
                )}
                {event?.record?.total?.count > 0 && (
                  <div>
                    Record:{" "}
                    <strong>
                      {event?.record?.total?.wins}-{event?.record?.total?.losses}-
                      {event?.record?.total?.ties}
                    </strong>
                  </div>
                )}
                {epaLine && eventMatches.some((m) => m.status === "Completed") && (
                  <div>
                    EPA:{" "}
                    <strong>
                      {epaLine.start} {"→"} {epaLine.end}
                    </strong>{" "}
                    (<EpaChangeSpan text={epaLine.change} />)
                  </div>
                )}
              </div>
              <div className="flex flex-row flex-wrap mb-2">
                {year.year >= 2016 ? (
                  <>
                    {epaCard(
                      event?.epa?.breakdown?.auto_points?.toFixed(1),
                      "Auto",
                      Category10Colors[0]
                    )}
                    {epaCard(
                      event?.epa?.breakdown?.teleop_points?.toFixed(1),
                      "Teleop",
                      Category10Colors[1]
                    )}
                    {epaCard(
                      event?.epa?.breakdown?.endgame_points?.toFixed(1),
                      "Endgame",
                      Category10Colors[2]
                    )}
                    {epaCard(
                      event?.epa?.breakdown?.total_points?.toFixed(1),
                      "Total",
                      Category10Colors[3]
                    )}
                  </>
                ) : (
                  epaCard(
                    event?.epa?.breakdown?.total_points?.toFixed(1),
                    "Total",
                    Category10Colors[0]
                  )
                )}
              </div>
            </div>
            <div className="w-full lg:w-3/4 h-full pl-4 overflow-x-scroll lg:overflow-x-auto overflow-y-hidden">
              <MatchTable
                year={year.year}
                teamNum={teamNum}
                matches={eventMatches}
                myAlliance={alliance}
                groups={groups}
                valueColumn={epaChangeColumn}
                shortPlayoffNames
              />
            </div>
          </div>
        );
      })}
      {narrowLayout.box === "end" && media && (
        <div data-overview="photo-end" className="lg:hidden h-[250px] w-[300px] my-4 relative">
          <RobotPhoto address={media} onFailed={onPhotoFailed} />
        </div>
      )}
    </div>
  );
};

export default OverviewSection;
