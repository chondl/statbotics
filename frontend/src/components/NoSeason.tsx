import React from "react";

import ContentDrawn from "./ContentDrawn";

// The year without an FRC season: no file is ever written for it, so no read is made.
export const NO_SEASON = 2021;

// What a season's page shows for that year in place of its data. Not a failed read:
// nothing is reported.
export default function NoSeason() {
  return (
    <div className="w-full flex justify-center my-8 text-gray-600" role="status">
      There was no {NO_SEASON} season.
      <ContentDrawn />
    </div>
  );
}
