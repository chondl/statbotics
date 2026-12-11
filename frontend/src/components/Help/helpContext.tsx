"use client";

import { createContext, useContext, useEffect, useState } from "react";

import { CURR_YEAR } from "../../constants";
import { isBeforeWeek1, helpYear } from "../../help/route";
import { PanelContext } from "../../help/panels";
import { AppContext } from "../../pagesContent/context";

// A page may set the season and the "before Week 1" flag of its help panels directly (the
// home page does, for its preseason state). Without it, the season comes from the address
// or the page's chosen year, and "before Week 1" from the season's teams when loaded.
export const HelpOverride = createContext<Partial<PanelContext> | null>(null);

export function useHelpContext(): PanelContext {
  const override = useContext(HelpOverride);
  const app = useContext(AppContext);
  const [pathname, setPathname] = useState("");

  useEffect(() => {
    setPathname(window.location.pathname);
  }, []);

  const year = override?.year ?? helpYear(pathname, app?.year ?? CURR_YEAR);
  const teamYears = app?.teamYearDataDict?.[CURR_YEAR]?.team_years ?? null;
  const beforeWeek1 =
    override?.beforeWeek1 ?? (year === CURR_YEAR && isBeforeWeek1(teamYears as any));
  return { year, currYear: CURR_YEAR, beforeWeek1 };
}
