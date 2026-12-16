// R4.8: the Matches page's old addresses, which the Records page replaced, and where they
// go. The site is a static export and the hash never reaches a server, so the Matches page
// redirects itself (replacing the history entry). No end date. Import-free, erasable
// TypeScript, tested by tests/recordsRedirect.test.mjs.
//
// | Old address                                         | Opens                                         |
// |-----------------------------------------------------|-----------------------------------------------|
// | The Noteworthy tab, any year and filters            | /records/highest-scores, same year and filters |
// |   (/matches?year=2026&week=3#noteworthy)            |   (/records/highest-scores?year=2026&week=3)   |
// | The Matches page of a past season (/matches?year=2025) | /records/highest-scores?year=2025          |

export const RECORDS_REDIRECT_BOARD = "/records/highest-scores";

// The Noteworthy tab's address parameters, each the same name and values on the Records
// page (the Records interface, section 5), in the Records page's order.
const CARRIED = ["year", "week", "country", "state", "district", "playoff"];

const FIRST_SEASON = 2002;

// Where an address of the Matches page goes, or null when it stays.
export function recordsRedirect(
  loc: { search: string; hash: string },
  currYear: number
): string | null {
  const q = new URLSearchParams(loc.search);
  const year = Number(q.get("year"));
  const past = Number.isInteger(year) && year >= FIRST_SEASON && year < currYear;
  if (loc.hash !== "#noteworthy" && !past) return null;
  const out = new URLSearchParams();
  for (const key of CARRIED) {
    const value = q.get(key);
    if (value !== null && value !== "") out.set(key, value);
  }
  const s = out.toString();
  return s ? `${RECORDS_REDIRECT_BOARD}?${s}` : RECORDS_REDIRECT_BOARD;
}
