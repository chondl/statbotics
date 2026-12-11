// The visitor's place for the home page's "nearest" rule (contract amendment A5).
// Import-free, erasable TypeScript.

// `/cdn-cgi/trace` answers plain text, one `key=value` per line; `colo` is the airport
// code of the Cloudflare data center serving the visitor.
export function parseTraceColo(text: string): string | null {
  if (typeof text !== "string") return null;
  for (const line of text.split(/\r?\n/)) {
    const eq = line.indexOf("=");
    if (eq < 0) continue;
    if (line.slice(0, eq).trim() !== "colo") continue;
    const code = line.slice(eq + 1).trim().toUpperCase();
    return /^[A-Z]{3}$/.test(code) ? code : null;
  }
  return null;
}

export type ColoTable = { [code: string]: [number, number] };

// The data center's coordinates from the static table, or null when it is not there.
export function placeOfColo(
  colo: string | null,
  table: ColoTable | null
): { lat: number; lon: number } | null {
  if (!colo || !table || typeof table !== "object") return null;
  const p = Object.prototype.hasOwnProperty.call(table, colo) ? table[colo] : null;
  if (!Array.isArray(p) || p.length !== 2) return null;
  const [lat, lon] = p;
  if (typeof lat !== "number" || typeof lon !== "number") return null;
  if (!isFinite(lat) || !isFinite(lon)) return null;
  return { lat, lon };
}
