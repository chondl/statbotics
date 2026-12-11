"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";

import { teamPartStart } from "../api/core/teamParts";
import { IconPart, loadIconPart, peekIconPart } from "../api/icons";
import { readJson, writeJson } from "../utils/safeStorage";
import {
  IconEntry,
  SHOW_TEAM_ICONS_KEY,
  iconEntry,
  iconTile,
  showTeamIcons,
} from "./teamIconLookup";

// One team's icon (contract 5.5). Loads the season's icon file after the component
// is on screen; until then, and when the team has none, the placeholder.
export function useTeamIcon(team: number, year: number): { icon: string | null; white: boolean } {
  const start = teamPartStart(team);
  const [part, setPart] = useState<IconPart | null | undefined>(() => peekIconPart(year, start));

  useEffect(() => {
    let alive = true;
    setPart(peekIconPart(year, start));
    if (!team || !year) return;
    loadIconPart(year, start).then((p) => {
      if (alive) setPart(p);
    });
    return () => {
      alive = false;
    };
  }, [team, year, start]);

  const entry = iconEntry(part, team);
  return { icon: entry?.icon ?? null, white: entry?.white ?? false };
}

// Icons for many teams at once (the bubble charts): loads every part they need and
// gives a lookup that changes as parts arrive.
export function useTeamIcons(
  teams: number[],
  year: number,
  enabled: boolean = true
): (team: number) => IconEntry | null {
  const starts = useMemo(
    () => Array.from(new Set(teams.map((t) => teamPartStart(t)))).sort((a, b) => a - b),
    [teams]
  );
  const startsKey = starts.join(",");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!enabled || !year) return;
    let alive = true;
    startsKey
      .split(",")
      .filter((s) => s !== "")
      .forEach((s) => {
        const start = Number(s);
        // Loaded already; a failed file is read again once its failure has expired.
        if (peekIconPart(year, start)) return;
        loadIconPart(year, start).then(() => {
          if (alive) setVersion((v) => v + 1);
        });
      });
    return () => {
      alive = false;
    };
  }, [startsKey, year, enabled]);

  return useCallback(
    (team: number) => iconEntry(peekIconPart(year, teamPartStart(team)), team),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [year, version]
  );
}

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch (e) {
    return null;
  }
}

// The "Show team icons" setting, shared by both bubble charts on this device.
export function useShowTeamIcons(): [boolean, (value: boolean) => void] {
  const [show, setShow] = useState(true);
  useEffect(() => {
    setShow(showTeamIcons(readJson<unknown>(storage(), SHOW_TEAM_ICONS_KEY, true)));
  }, []);
  const update = useCallback((value: boolean) => {
    setShow(value);
    writeJson(storage(), SHOW_TEAM_ICONS_KEY, value);
  }, []);
  return [show, update];
}

// The icon square. Without a size it is 16 pixels on a phone and 20 on a computer.
export function TeamIcon({ team, year, size }: { team: number; year: number; size?: 16 | 20 | 40 }) {
  const { icon, white } = useTeamIcon(team, year);
  const tile = iconTile(icon ? { icon, white } : null);
  const style: React.CSSProperties = {
    backgroundColor: tile ?? undefined,
    backgroundImage: icon ? `url("${icon}")` : undefined,
    boxShadow: icon && !white ? undefined : "inset 0 0 0 1px rgba(0,0,0,.08)",
  };
  if (size) {
    style.width = size;
    style.height = size;
  }
  return (
    <span
      aria-hidden="true"
      className={
        "inline-block flex-none bg-cover bg-center bg-no-repeat " +
        (size === 40 ? "rounded-md" : "rounded-sm") +
        (size ? "" : " w-4 h-4 md:w-5 md:h-5")
      }
      style={style}
    />
  );
}

export default TeamIcon;
