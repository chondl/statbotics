// The idle set in the browser (core/idleSet.ts): installed once per page load by _app.tsx,
// it starts once the first page's content is drawn (the page collector's own signal,
// ContentDrawn) and the browser is idle with no page read in flight, once per visit: the
// tab's session storage keeps that it ran (IDLE_SET_KEY).
import { whenContentDrawn } from "../components/ContentDrawn";
import { CURR_YEAR } from "../constants";
import { followsTeam } from "../home/useFollow";
import { readJson, sessionStorageOrNull, writeJson } from "../utils/safeStorage";
import { startIdleSet } from "./core/idleSet";
import { visitorPlace } from "./home";
import { headStart, whenQuiet } from "./storage";

export const IDLE_SET_KEY = "statbotics.idleSet.v1";

let installed = false;
// With session storage blocked, the visit is this page load.
let taken = false;

function takeVisit(): boolean {
  const storage = sessionStorageOrNull();
  if (taken || readJson<boolean>(storage, IDLE_SET_KEY, false) === true) return false;
  taken = true;
  writeJson(storage, IDLE_SET_KEY, true);
  return true;
}

export function installIdleSet(): void {
  if (installed || typeof document === "undefined") return;
  installed = true;
  startIdleSet({
    currYear: CURR_YEAR,
    connection: () =>
      (navigator as unknown as { connection?: { saveData?: boolean; effectiveType?: string } })
        .connection,
    whenDrawn: whenContentDrawn,
    whenQuiet,
    takeVisit,
    followsTeam,
    headStart,
    findPlace: visitorPlace,
  });
}
