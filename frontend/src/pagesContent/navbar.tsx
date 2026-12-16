"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { BsThreeDots } from "react-icons/bs";
import { GiHamburgerMenu as HamburgerIcon } from "react-icons/gi";
import WindowedSelect, { createFilter } from "react-windowed-select";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { Fetched } from "../api/core/fetched";
import { readEventsList, readTeamsList } from "../api/header";
import DataStatus from "../components/DataStatus";
import { TeamSearchOption } from "../components/TeamSearchOption";
import { REPO_URL } from "../constants";
import { ShortEvent, ShortTeam } from "../types/data";
import { classnames, formatTeamNumber } from "../utils";
import { SearchOption, buildSearchOptions } from "./searchOptions";

const loaderProp = ({ src }) => {
  return src;
};

type SearchSelectProps = {
  options: SearchOption[];
  loading: boolean;
  // A list search needs that could not be read: its status line is the menu's message.
  missing: Fetched<unknown> | null;
  onSelect: (value: string) => void;
  // The box was focused or typed in: the lists it searches are needed.
  onUse: () => void;
};

// Defined at module level, not inside Navbar: a component declared inside
// another is a new type on every render, so React would remount the select
// (dropping typed text and focus) whenever Navbar re-renders, e.g. when the
// team and event lists finish loading.
const SearchSelect = ({ options, loading, missing, onSelect, onUse }: SearchSelectProps) => {
  return (
    <WindowedSelect
      instanceId={"team-select"}
      className="w-60 md:max-[919px]:w-40 text-xs mr-2 text-gray-800"
      styles={{
        menu: (provided) => ({ ...provided, zIndex: 9999 }),
      }}
      options={options}
      // Nothing stays selected: the box is a launcher, and goes back to its
      // placeholder once a choice has navigated away.
      value={null}
      isLoading={loading}
      loadingMessage={() => "Loading teams and events…"}
      noOptionsMessage={() => (missing ? <DataStatus result={missing} /> : "No options")}
      onFocus={onUse}
      onInputChange={(text: string) => {
        if (text) onUse();
      }}
      onChange={(e: any) => {
        if (e) {
          onSelect(e.value);
        }
      }}
      placeholder="Search Teams and Events"
      filterOption={createFilter({ ignoreAccents: false })}
      windowThreshold={50}
      components={{
        Option: TeamSearchOption,
      }}
    />
  );
};

const Navbar = () => {
  const router = useRouter();

  const [toggle, setToggle] = useState(false);

  const [teams, setTeams] = useState<Fetched<ShortTeam[]> | null>(null);
  const [events, setEvents] = useState<Fetched<ShortEvent[]> | null>(null);

  // The lists of every team and event are read only once search is used: no page's first
  // view needs them.
  const [searchUsed, setSearchUsed] = useState(false);
  const onUse = useCallback(() => setSearchUsed(true), []);

  useEffect(() => {
    if (!searchUsed) return;
    readTeamsList().then(setTeams);
  }, [searchUsed]);

  useEffect(() => {
    if (!searchUsed) return;
    readEventsList().then(setEvents);
  }, [searchUsed]);

  // A list that cannot be read: search offers nothing and shows the status line (F6.1).
  const missing = [teams, events].find((r) => r?.status === "missing") ?? null;
  const allOptions = useMemo(
    () =>
      missing
        ? []
        : buildSearchOptions(
            teams?.status === "ok" ? teams.data : null,
            events?.status === "ok" ? events.data : null,
            formatTeamNumber
          ),
    [missing, teams, events]
  );
  const loading = searchUsed && !missing && (teams === null || events === null);

  const onSelect = (value: string) => {
    router.push(value);
    setToggle(false);
  };

  const searchSelect = (
    <SearchSelect
      options={allOptions}
      loading={loading}
      missing={missing}
      onSelect={onSelect}
      onUse={onUse}
    />
  );

  // The computer header (from md, 768 px) needs about 900 px at its full spacing; from 768
  // to 919 px the `md:max-[919px]:` classes tighten the gaps and narrow the search box so
  // that every link and the box fit (tests/pages/header.test.mjs).
  return (
    <div className="w-full flex flex-col shadow-md text-gray-100" style={{ background: "#343A40" }}>
      <div className="body-font sticky top-0 z-50 px-4 py-3 flex">
        <Link href="/" className="flex items-center gap-2 text-xl font-thin mr-8 md:max-[919px]:mr-4">
          <Image
            src="/circ_favicon.ico"
            alt="logo"
            width={30}
            height={30}
            loader={loaderProp}
            unoptimized
          />
          Statbotics
        </Link>
        <div className="hidden md:flex items-center text-base text-gray-300 hover:text-gray-100 font-thin mr-4 md:max-[919px]:mr-2.5">
          <Link href="/teams">Teams</Link>
        </div>
        <div className="hidden md:flex items-center text-base text-gray-300 hover:text-gray-100 font-thin mr-4 md:max-[919px]:mr-2.5">
          <Link href="/events">Events</Link>
        </div>
        <div className="hidden md:flex items-center text-base text-gray-300 hover:text-gray-100 font-thin mr-4 md:max-[919px]:mr-2.5">
          <Link href="/matches">Matches</Link>
        </div>
        <div className="hidden md:flex items-center text-base text-gray-300 hover:text-gray-100 font-thin">
          <Link href="/records">Records</Link>
        </div>
        <div className="hidden md:inline dropdown dropdown-end dropdown-hover" tabIndex={0}>
          <div className="h-10 flex items-center ml-4 md:max-[919px]:ml-2.5 cursor-pointer">
            <p className="h-auto text-base text-gray-300 hover:text-gray-100 font-thin">Misc</p>
          </div>
          <ul
            tabIndex={0}
            className="h-auto w-40 dropdown-content p-2 rounded shadow-lg bg-white text-gray-800"
          >
            <li>
              <Link href="/compare">
                <div className="w-36 py-1 text-sm text-center">Compare Teams</div>
              </Link>
            </li>
          </ul>
        </div>
        <div className="flex-grow" />
        <div className="hidden md:flex items-center text-base text-gray-300 hover:text-gray-100 font-thin mr-4 md:max-[919px]:mr-2.5">
          <Link href="/docs/api">API</Link>
        </div>
        <div className="hidden md:flex items-center text-base text-gray-300 hover:text-gray-100 font-thin mr-4 md:max-[919px]:mr-2.5">
          <Link href="/blog">Blog</Link>
        </div>
        <div className="dropdown dropdown-end dropdown-hover" tabIndex={0}>
          <BsThreeDots className="no_hover_icon mr-4 md:max-[919px]:mr-2.5 text-gray-300 hover:text-gray-100" />
          <ul
            tabIndex={0}
            className="h-auto w-40 dropdown-content p-2 rounded shadow-lg bg-white text-gray-800"
          >
            <li>
              <Link
                href={REPO_URL}
                target="_blank"
                rel="noopener noreferrer"
              >
                <div className="w-36 py-1 text-sm text-center">View GitHub</div>
              </Link>
            </li>
            <li>
              <Link
                href="https://www.buymeacoffee.com/statbotics"
                target="_blank"
                rel="noopener noreferrer"
              >
                <div className="w-36 py-1 text-sm text-center">Buy Me a Coffee</div>
              </Link>
            </li>
          </ul>
        </div>
        <div className="hidden md:flex items-center gap-2 font-thin text-gray-800">
          {searchSelect}
        </div>
        <div className="md:hidden flex ml-auto items-center">
          <button type="button" className="outline-none" onClick={() => setToggle(!toggle)}>
            <HamburgerIcon className="w-6 h-6" />
          </button>
        </div>
      </div>
      <div
        className={classnames(
          "pt-0 border-t-[1px] border-gray-500 w-full flex flex-col gap-2",
          "md:hidden", // Hide on desktop
          !toggle && "hidden"
        )}
      >
        <div className="h-2" />
        <Link href="/teams" className="ml-4" onClick={() => setToggle(false)}>
          Teams
        </Link>
        <Link href="/events" className="ml-4" onClick={() => setToggle(false)}>
          Events
        </Link>
        <Link href="/matches" className="ml-4" onClick={() => setToggle(false)}>
          Matches
        </Link>
        <Link href="/records" className="ml-4" onClick={() => setToggle(false)}>
          Records
        </Link>
        <Link href="/docs/api" className="ml-4" onClick={() => setToggle(false)}>
          API
        </Link>
        <Link href="/blog" className="ml-4" onClick={() => setToggle(false)}>
          Blog
        </Link>
        <div className="my-2 h-[1px] bg-gray-600" />
        <div className="mx-auto">{searchSelect}</div>
        <div className="h-2" />
      </div>
    </div>
  );
};

export default Navbar;
