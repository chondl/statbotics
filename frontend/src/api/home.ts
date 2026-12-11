// The home page's data (contract 5.6, amendment A5): two fixed files re-read with
// `cache: "no-cache"`, and the visitor's place from Cloudflare's trace address. Nothing
// here reaches the mirror's server.
import { ColoTable, parseTraceColo, placeOfColo } from "../home/trace";
import { HomeListing, HomeLive } from "../types/home";
import { Fetched } from "./core/fetched";
import { readFixed } from "./storage";

export { parseTraceColo };

export function getHomeListing(): Promise<Fetched<HomeListing>> {
  return readFixed<HomeListing>("home/listing", { revalidate: true });
}

export function getHomeLive(): Promise<
  Fetched<HomeLive> & { visitor?: { lat: number; lng: number } | null }
> {
  return readFixed<HomeLive>("home/live", { revalidate: true });
}

async function readText(url: string): Promise<string | null> {
  try {
    const res = await fetch(url);
    return res.ok ? await res.text() : null;
  } catch (e) {
    return null;
  }
}

// The city of the Cloudflare data center serving the visitor, or null. `/cdn-cgi/trace`
// is answered by Cloudflare on the site's own address; `colos.json` is a static file of
// the site. Used in the browser only, never stored or sent.
export async function visitorPlace(): Promise<{ lat: number; lon: number } | null> {
  const [trace, table] = await Promise.all([
    readText("/cdn-cgi/trace"),
    readText("/data/colos.json"),
  ]);
  if (trace === null || table === null) return null;
  try {
    return placeOfColo(parseTraceColo(trace), JSON.parse(table) as ColoTable);
  } catch (e) {
    return null;
  }
}
