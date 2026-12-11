import React from "react";

import { caHalfNote } from "./caHalf";

// The one line under a list filtered to California or a half for a season before
// California was a district (item 7, owner's choice 7).
const CaHalfNote = ({ district, year }: { district: string | null | undefined; year: number }) => {
  const note = caHalfNote(district, year);
  if (!note) return null;
  return <div className="w-full text-center text-sm text-gray-600 mb-4">{note}</div>;
};

export default CaHalfNote;
