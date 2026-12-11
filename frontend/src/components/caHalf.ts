// NorCal and SoCal (item 7): the two halves of the California district, from 2026.
// Import-free, erasable TypeScript, tested by tests/caHalf.test.mjs.
//
// `district=norcal` / `district=socal` means `district == "ca" AND ca_half == value`
// (contract 2.2). A row whose `ca_half` is absent (a file written before the round) or
// null is in neither half.

export const CA_DISTRICT_FIRST_YEAR = 2026;

export const CA_HALF_NOTE =
  "California became a district in 2026. For 2025 and earlier, choose California in the State filter.";

const HALF_LABELS: { [half: string]: string } = { norcal: "NorCal", socal: "SoCal" };

export function isCaHalf(value: unknown): value is "norcal" | "socal" {
  return value === "norcal" || value === "socal";
}

export function caHalfLabel(half: string | null | undefined): string | null {
  return (half && HALF_LABELS[half]) || null;
}

// The District filter's test for one row.
export function matchesDistrict(
  datum: { district?: string | null; ca_half?: string | null },
  value: string
): boolean {
  if (value === "regionals") return datum?.district === null;
  if (isCaHalf(value)) return datum?.district === "ca" && datum?.ca_half === value;
  return datum?.district === value;
}

// The line under a table when California or a half is chosen for a season before
// California was a district (owner's choice 7); null otherwise.
export function caHalfNote(district: string | null | undefined, year: number): string | null {
  if (district !== "ca" && !isCaHalf(district)) return null;
  return year < CA_DISTRICT_FIRST_YEAR ? CA_HALF_NOTE : null;
}
