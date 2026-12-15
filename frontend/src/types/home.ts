// The two home page files (contract 3.5): `home/listing` and `home/live`.
// Type-only module: import-free.

export type HomeTeam = [number, string];

export type HomeListingEvent = {
  name: string;
  city: string | null;
  state: string | null;
  country: string | null;
  district: string | null;
  start_date: string;
  end_date: string;
  timezone: string | null;
  type: string;
  week: number | null;
  lat: number | null;
  lng: number | null;
  video: string | null;
  teams: HomeTeam[];
};

export type HomeShortEvent = {
  key: string;
  name: string;
  start_date: string;
  week: number | null;
  state: string | null;
  country: string | null;
};

export type HomeStrength = { rank: number; of: number; top_8_epa: number };

export type HomeWeek = {
  week: number;
  first_start: string;
  last_start: string;
  events: number;
  types: { [type: string]: number };
  countries: string[];
};

export type HomePreseason = {
  first_start_date: string | null;
  counts: { events: number; teams: number; rookies: number; countries: number };
  weeks: HomeWeek[];
  events_by_type: { [type: string]: number };
  teams_by_country: { [country: string]: number };
  championship: {
    key: string;
    name: string;
    start_date: string;
    end_date: string;
    city: string | null;
    state: string | null;
  } | null;
  first_events: {
    key: string;
    name: string;
    start_date: string;
    state: string | null;
    country: string | null;
  }[];
  top_projected: {
    team: number;
    name: string;
    norm_epa: number | null;
    first_event: { key: string; name: string; week: number | null } | null;
  }[];
  last_champions: { event: string; teams: number[]; names?: (string | null)[] | null } | null;
  last_top: { team: number; name: string; norm_epa: number | null }[];
};

export type HomeListing = {
  year: number;
  changed_at: string;
  events: { [key: string]: HomeListingEvent };
  next: string[];
  next_five: HomeShortEvent[];
  strength: { [key: string]: HomeStrength };
  // Every week of the season (leftover 5.4), all season long.
  weeks: HomeWeek[];
  preseason: HomePreseason | null;
};

// One match row: the shape of contract 5.4's MatchRowData.
export type HomeMatchRow = {
  key: string;
  name: string;
  red: number[];
  blue: number[];
  red_alliance: string | null;
  blue_alliance: string | null;
  red_score: number | null;
  blue_score: number | null;
  winner: "red" | "blue" | "tie" | null;
  pred_winner: "red" | "blue" | null;
  red_win_prob: number | null;
  red_score_pred: number | null;
  blue_score_pred: number | null;
  time: number;
  predicted_time: number | null;
  status: string;
};

export type HomeStage = "not_started" | "quals" | "selection" | "playoffs" | "finished";

// [team, rank, wins, losses, ties, epa, rps_per_match]. The EPA is null when the builder
// has none (Normalized EPA, sent before the season's first match, is an optional column).
export type HomeRankingRow = [
  number,
  number | null,
  number | null,
  number | null,
  number | null,
  number | null,
  number | null
];

export type HomeLiveEvent = {
  stage: HomeStage;
  qual_played: number;
  qual_total: number;
  playoff_played: number;
  recent: HomeMatchRow[];
  upcoming: HomeMatchRow[];
  ranking: HomeRankingRow[];
  champion: { chip: string; name: string; teams: number[] } | null;
};

export type HomeLive = {
  year: number;
  changed_at: string;
  checked_at: string;
  events: { [key: string]: HomeLiveEvent };
};
