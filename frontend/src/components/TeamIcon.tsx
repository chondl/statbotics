"use client";

import Image from "next/image";
import React, { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

import { teamPartStart } from "../api/core/teamParts";
import { iconImageUrls, loadSheetIndex, peekSheetIndex } from "../api/icons";
import { iconSheetUrl } from "../api/storage";
import { readJson, writeJson } from "../utils/safeStorage";
import {
  IconEntry,
  SHOW_TEAM_ICONS_KEY,
  SheetIndex,
  cellStyle,
  iconCell,
  iconTile,
  showTeamIcons,
} from "./teamIconLookup";

// A season's sheet index for one team's part. Loads it after the component is on
// screen; until then, and when it cannot be read, null or undefined (the placeholder).
function useSheetIndex(team: number, year: number): SheetIndex | null | undefined {
  const start = teamPartStart(team);
  const [index, setIndex] = useState<SheetIndex | null | undefined>(() => peekSheetIndex(year, start));

  useEffect(() => {
    let alive = true;
    setIndex(peekSheetIndex(year, start));
    if (!team || !year) return;
    loadSheetIndex(year, start).then((i) => {
      if (alive) setIndex(i);
    });
    return () => {
      alive = false;
    };
  }, [team, year, start]);

  return index;
}

// Whether the screen is at least Tailwind's `md` width, where an unsized icon is 20
// pixels instead of 16. One media query shared by every icon on the page.
const WIDE_QUERY = "(min-width: 768px)";
function subscribeWide(onChange: () => void): () => void {
  const mq = window.matchMedia(WIDE_QUERY);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}
const wideNow = () => window.matchMedia(WIDE_QUERY).matches;
const wideOnServer = () => false;

// Icons for many teams at once (the bubble charts): one image address per team, cropped
// from the sheets. Loads the sheet index of every part the teams need; a team's image is
// made the first time the lookup asks for it, so only the teams drawn as icons are
// cropped. The lookup changes as indexes and images arrive.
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
  const urls = useRef({ year, byTeam: new Map<number, string>() });
  const pending = useRef(new Set<number>());

  if (urls.current.year !== year) {
    urls.current = { year, byTeam: new Map() };
    pending.current = new Set();
  }

  useEffect(() => {
    if (!enabled || !year) return;
    let alive = true;
    startsKey
      .split(",")
      .filter((s) => s !== "")
      .forEach((s) => {
        const start = Number(s);
        // Loaded already; a failed index is read again once its failure has expired.
        if (peekSheetIndex(year, start)) return;
        loadSheetIndex(year, start).then(() => {
          if (alive) setVersion((v) => v + 1);
        });
      });
    return () => {
      alive = false;
    };
  }, [startsKey, year, enabled]);

  // Asks for the images of the teams queued since the last flush. Runs after the caller
  // has finished drawing, never during a render; a new version only when images arrived,
  // so a sheet that cannot be read does not start a loop of redraws.
  const flush = useCallback(() => {
    const asked = Array.from(pending.current);
    pending.current = new Set();
    if (asked.length === 0) return;
    const target = urls.current;
    iconImageUrls(target.year, asked).then((got) => {
      if (got.size === 0 || urls.current !== target) return;
      got.forEach((url, team) => target.byTeam.set(team, url));
      setVersion((v) => v + 1);
    });
  }, []);

  // `version` changes the lookup's identity so the chart redraws when indexes or images
  // arrive.
  return useCallback(
    (team: number) => {
      void version;
      const cell = iconCell(peekSheetIndex(year, teamPartStart(team)), team);
      if (!cell) return null;
      const url = urls.current.byTeam.get(team);
      if (url) return { icon: url, white: cell.white };
      if (pending.current.size === 0) Promise.resolve().then(flush);
      pending.current.add(team);
      return null;
    },
    [year, version, flush]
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

// The icon square: the team's cell of the season's sheet, drawn with CSS. Without a size
// it is 16 pixels on a phone and 20 on a computer.
// A sheet image that fails to load leaves the placeholder tile, whatever the icon's kind:
// a hidden image of the same address (one request with the CSS background) reports the
// failure, which CSS cannot.
export function TeamIcon({ team, year, size }: { team: number; year: number; size?: 16 | 20 | 40 }) {
  const cell = iconCell(useSheetIndex(team, year), team);
  const wide = useSyncExternalStore(subscribeWide, wideNow, wideOnServer);
  const px = size ?? (wide ? 20 : 16);
  const sheetUrl = cell ? iconSheetUrl(cell.sheet) : null;
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const failed = sheetUrl !== null && failedUrl === sheetUrl;
  const drawn = cell && !failed ? cell : null;
  const tile = iconTile(cell, failed);
  const style: React.CSSProperties = {
    backgroundColor: tile ?? undefined,
    boxShadow: drawn && !drawn.white ? undefined : "inset 0 0 0 1px rgba(0,0,0,.08)",
    ...(drawn && sheetUrl ? cellStyle(drawn, sheetUrl, px) : {}),
  };
  if (size) {
    style.width = size;
    style.height = size;
  }
  return (
    <span
      aria-hidden="true"
      className={
        "inline-block flex-none bg-no-repeat " +
        (size === 40 ? "rounded-md" : "rounded-sm") +
        (size ? "" : " w-4 h-4 md:w-5 md:h-5")
      }
      style={style}
    >
      {sheetUrl && !failed ? (
        <Image
          src={sheetUrl}
          alt=""
          width={1}
          height={1}
          loading="eager"
          hidden
          onError={() => setFailedUrl(sheetUrl)}
        />
      ) : null}
    </span>
  );
}

export default TeamIcon;
