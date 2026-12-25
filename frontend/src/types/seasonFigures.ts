// The season-file build's two families of prepared files and the setting that decides
// whether live seasons' event and team files still carry the old fields. The shapes are the
// shared contract backend/tests/data/season_file_shapes.json, which
// tests/seasonShapes.test.mjs holds these types to; the builders are
// backend/src/site/season_figures.py.
import type { APIYear, CAHalf } from "./api";

// The normalised-EPA table of a season: the 101 quantiles of its season teams' EPAs
// (ascending; equal points are possible) and the normalised EPA at each. A team event's
// normalised EPA is the interpolation at its epa.total_points, then Math.trunc(v + 0.5).
export type NormEpaTable = {
  epa: number[];
  norm: number[];
};

// season_figures/{year}: `year` exactly as an event file carries it, and the table, null for
// a season with no season team. A live season's file also names `event_digests`: each event
// file of the season, by event key, by the digest the same publish's index names it by (the
// first 12 hex digits of the SHA-256 of its bytes); a page joins an event file only with the
// file naming its digest (Choice 3). A past season's file names none.
export type SeasonFiguresFile = {
  year: APIYear;
  norm_epa: NormEpaTable | null;
  event_digests?: { [eventKey: string]: string };
};

// One team's row of a season: exactly the entry of team/{team}'s team_years for that season.
export type TeamFiguresRow = {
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
  ca_half: CAHalf | null;
  ca_half_epa_rank: number | null;
  ca_half_epa_percentile: number | null;
};

// team_figures/{year}.part={start}: every team year of a live season in the part's team
// range, keyed by the team number as text.
export type TeamFiguresPart = {
  year: number;
  start: number;
  teams: { [team: string]: TeamFiguresRow };
};

// SEASON_WIDE_FIELDS: `embedded` (live seasons' files carry the old fields, as before) or
// `left_out` (a live season's event file has no `year` and no team event `epa.norm`; its
// team/{team} has no `team.norm_epa`, and its current season's row only these keys).
export type SeasonWideFields = "embedded" | "left_out";

export type CurrentRowLeftOut = Pick<TeamFiguresRow, "year" | "team" | "ca_half">;
