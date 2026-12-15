import {
  APIEvent,
  APIMatch,
  APITeam,
  APITeamEvent,
  APITeamMatch,
  APITeamYear,
  APIYear,
  CAHalf,
  emptyAPIYear,
} from "./api";

export type TeamYearsData = {
  year: APIYear;
  team_years: APITeamYear[];
};

export const emptyTeamYearsData: TeamYearsData = {
  year: emptyAPIYear,
  team_years: [],
};

export type TeamYearData = {
  year: APIYear;
  team: APITeam;
  team_year: APITeamYear;
  team_events: APITeamEvent[];
  matches: APIMatch[];
  team_matches: APITeamMatch[];
};

// One entry of team/{team}'s team_years (backend/src/site/team.py _read_team).
export type TeamYearStat = {
  year: number;
  team: number;
  norm_epa: number | null;
  unitless_epa: number | null;
  epa_rank: number | null;
  epa_percentile: number | null;
  country_epa_rank: number | null;
  country_epa_percentile: number | null;
  district_epa_rank: number | null;
  district_epa_percentile: number | null;
  state_epa_rank: number | null;
  state_epa_percentile: number | null;
  // Added in community round 1 (contract 2.2).
  ca_half?: CAHalf | null;
  ca_half_epa_rank?: number | null;
  ca_half_epa_percentile?: number | null;
};

export type TeamData = {
  team: APITeam;
  team_years: TeamYearStat[];
};

export type NoteworthyData = { [board: string]: APIMatch[] };

export type UpcomingRow = { match: APIMatch; event_name: string };

export type EventsData = {
  year: APIYear;
  events: APIEvent[];
};

export const emptyEventData: EventsData = {
  year: emptyAPIYear,
  events: [],
};

export type EventData = {
  event: APIEvent;
  matches: APIMatch[];
  team_events: APITeamEvent[];
  team_matches: APITeamMatch[];
  year: APIYear;
  // Added in community round 1 (contract 1.3). `alliances` is in every season's event
  // files (F8.1), null before alliance selection; the other two are absent in files
  // written before the round.
  alliances: EventAlliances | null;
  playoff_groups?: PlayoffGroup[] | null;
  round_1_predictions?: Round1Prediction[] | null;
};

export type AllianceEntry = {
  number: number;
  name: string | null;
  chip: string;
  teams: number[];
  backup: { in: number; out: number } | null;
  win_event: number | null;
  record: { wins: number; losses: number; ties: number } | null;
};

export type EventAlliances = {
  complete: boolean;
  division: boolean;
  list: AllianceEntry[];
};

export type PlayoffGroup = {
  round: string;
  bracket: "upper" | "lower" | null;
  label: string;
  note: string | null;
};

export type Round1Prediction = {
  set_number: number;
  red: number;
  blue: number;
  red_score: number;
  blue_score: number;
  red_win_prob: number;
};

export type MatchData = {
  year: APIYear;
  event: APIEvent;
  team_events: APITeamEvent[];
  match: APIMatch;
  team_matches: APITeamMatch[];
};

export type ShortTeam = {
  team: string;
  name: string;
  active: boolean;
};

export type ShortEvent = {
  key: string;
  name: string;
};
