"use client";

import React, { useState } from "react";
import { MdOndemandVideo } from "react-icons/md";

import Link from "next/link";

import FollowButton from "../../components/FollowButton";
import { PhoneMatchHeader, PhoneMatchRow } from "../../components/PhoneMatchRow";
import { homeWebcast } from "../../components/quickLinks";
import {
  clock,
  latestResult,
  nextView,
  numberText,
  place,
  selectRecent,
  stageView,
  top8View,
} from "../../home/homeLogic";
import { followActions } from "../../home/useFollow";
import { HomeListingEvent, HomeLiveEvent, HomeMatchRow } from "../../types/home";
import { classnames } from "../../utils";
import { Contain } from "./contain";
import { MissingLine, Note, SectionTitle, StatusLineOf, TeamCell } from "./parts";

const ROW_GRID =
  "grid grid-cols-[16px_minmax(0,1fr)_40px] gap-x-2 gap-y-0.5 px-3 py-2.5 " +
  "md:grid-cols-[16px_minmax(0,2.4fr)_minmax(0,1.2fr)_340px_minmax(0,1.5fr)_36px] md:gap-3 md:py-0 md:min-h-[56px] md:items-center";

function Chevron({ open }: { open: boolean }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="currentColor"
      aria-hidden="true"
      className={classnames("w-4 h-4", open ? "text-gray-800" : "text-gray-500 -rotate-90")}
    >
      <path d="M4.516 7.548c0.436-0.446 1.043-0.481 1.576 0l3.908 3.747 3.908-3.747c0.533-0.481 1.141-0.446 1.574 0 0.436 0.445 0.408 1.197 0 1.615-0.406 0.418-4.695 4.502-4.695 4.502-0.217 0.223-0.502 0.335-0.787 0.335s-0.57-0.112-0.789-0.335c0 0-4.287-4.084-4.695-4.502s-0.436-1.17 0-1.615z" />
    </svg>
  );
}

function Label({ children }: { children: React.ReactNode }) {
  return <span className="md:hidden text-gray-500 mr-1">{children}</span>;
}

function Webcast({ eventKey, e, now }: { eventKey: string; e: HomeListingEvent; now: Date }) {
  const link = homeWebcast(eventKey, e, now);
  if (!link) return null;
  const live = link.live;
  return (
    <>
      {" · "}
      <a
        href={link.href}
        target="_blank"
        rel="noopener noreferrer"
        title="Webcast"
        aria-label="Webcast"
        onClick={(ev) => ev.stopPropagation()}
        className="relative inline-block w-4 h-4 align-[-4px] text-gray-600 hover:text-gray-800"
      >
        <MdOndemandVideo className="w-4 h-4" />
        {live && (
          <span
            aria-hidden="true"
            className="absolute -top-px -right-1 w-2 h-2 rounded-full bg-green-600 border-[1.5px] border-white"
          />
        )}
      </a>
    </>
  );
}

function LatestResult({ live }: { live: HomeLiveEvent | null }) {
  const r = latestResult(live?.recent ?? []);
  if (!r) return <span className="text-xs text-gray-500">No matches yet</span>;
  const bg = r.side === "red" ? "bg-[var(--light-red)]" : r.side === "blue" ? "bg-[var(--light-blue)]" : "bg-gray-100";
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span>{r.name}</span>
      <span className={classnames(bg, "inline-grid grid-cols-3 gap-x-2.5 px-2 py-px font-bold text-[13px]")}>
        {r.teams.map((t) => (
          <span key={t}>{t}</span>
        ))}
      </span>
      <span className="tabular-nums whitespace-nowrap">
        {r.side === "tie" ? r.winScore : <b>{r.winScore}</b>}–{r.loseScore}
      </span>
      {r.correct !== null && (
        <span
          className={classnames(
            "text-xs px-1.5 py-px rounded-sm",
            r.correct ? "bg-[var(--correct)]" : "bg-[var(--incorrect)]"
          )}
          aria-label={r.correct ? "Predicted correctly" : "Predicted incorrectly"}
          title={r.correct ? "Predicted correctly" : "Predicted incorrectly"}
        >
          {r.correct ? "✓" : "✗"}
        </span>
      )}
    </span>
  );
}

function EventRow({
  eventKey,
  e,
  live,
  open,
  now,
  today,
  onToggle,
  liveFailed,
}: {
  eventKey: string;
  e: HomeListingEvent;
  live: HomeLiveEvent | null;
  open: boolean;
  now: Date;
  today: string;
  onToggle: () => void;
  liveFailed: boolean;
}) {
  const stage = stageView(live, e, today);
  const next = nextView(live, now.getTime() / 1000);
  const notStarted = stage.pct === null;
  return (
    <div
      role="button"
      tabIndex={0}
      aria-expanded={open}
      onClick={onToggle}
      onKeyDown={(ev) => {
        if (ev.target === ev.currentTarget && (ev.key === "Enter" || ev.key === " ")) {
          ev.preventDefault();
          onToggle();
        }
      }}
      className={classnames(
        ROW_GRID,
        "text-sm cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-500 focus-visible:-outline-offset-2",
        open ? "bg-blue-50 hover:bg-blue-100" : "hover:bg-blue-100"
      )}
    >
      <span className="col-start-1 row-start-1 self-start mt-1 md:mt-0 md:self-center md:col-start-1 md:row-start-1">
        {!liveFailed && <Chevron open={open} />}
      </span>
      <div className="col-start-2 row-start-1 min-w-0 md:col-start-2 md:row-start-1">
        <Link
          href={`/event/${eventKey}`}
          onClick={(ev) => ev.stopPropagation()}
          className={classnames(
            "block font-bold text-blue-600 hover:underline",
            open ? "" : "truncate"
          )}
        >
          {e.name}
        </Link>
        <div className="text-xs text-gray-500 truncate">
          {place(e)}
          <Webcast eventKey={eventKey} e={e} now={now} />
        </div>
      </div>
      {!liveFailed && (
        <>
          <div className="col-start-2 col-span-2 row-start-2 flex items-center gap-2 md:block md:col-start-3 md:col-span-1 md:row-start-1">
            <span className="whitespace-nowrap">{stage.text}</span>
            {stage.pct !== null && (
              <div className="flex-1 h-1 bg-gray-200 rounded-sm overflow-hidden md:mt-1">
                <div className="h-full bg-blue-500" style={{ width: `${stage.pct}%` }} />
              </div>
            )}
          </div>
          <div
            className={classnames(
              "col-start-2 col-span-2 row-start-3 min-w-0 overflow-hidden md:col-start-4 md:col-span-1 md:row-start-1",
              notStarted ? "hidden md:block" : ""
            )}
          >
            <Label>Last</Label>
            <LatestResult live={live} />
          </div>
          <div
            className={classnames(
              "col-start-2 col-span-2 row-start-4 truncate md:col-start-5 md:col-span-1 md:row-start-1",
              next?.brk ? "text-orange-800" : ""
            )}
          >
            {next && (
              <>
                <Label>Next</Label>
                {next.text}
              </>
            )}
          </div>
        </>
      )}
      <div className="col-start-3 row-start-1 self-start md:self-center md:col-start-6 md:row-start-1">
        <FollowButton kind="event" id={eventKey} compact />
      </div>
    </div>
  );
}

function Matches({ rows }: { rows: HomeMatchRow[] }) {
  return (
    <div className="border-2 border-gray-300">
      <PhoneMatchHeader />
      {rows.map((m) => (
        <PhoneMatchRow key={m.key} row={m} />
      ))}
    </div>
  );
}

function Top8({
  live,
  names,
  year,
  followTeams,
}: {
  live: HomeLiveEvent | null;
  names: { [team: number]: string };
  year: number;
  followTeams: number[];
}) {
  const v = top8View(live, followTeams);
  if (!v.rows.length) return null;
  const line = (r: (typeof v.rows)[number]) => (
    <tr
      key={r.team}
      className={classnames(
        "border-b border-gray-200 h-[34px] md:h-[30px]",
        r.followed ? "bg-yellow-50 font-bold" : ""
      )}
    >
      <td className="text-center">{v.byRank ? r.rank ?? r.pos : r.pos}</td>
      <td className="overflow-hidden">
        <TeamCell team={r.team} name={names[r.team] ?? ""} year={year} />
      </td>
      {v.byRank && <td className="text-center whitespace-nowrap">{r.record ?? ""}</td>}
      <td className="text-center">{numberText(r.epa, 1)}</td>
    </tr>
  );
  return (
    <>
      <SectionTitle>{v.title}</SectionTitle>
      <table className="w-full table-fixed border-collapse text-sm">
        <thead>
          <tr className="border-b-2 border-gray-800 text-[13px]">
            <th className="w-10 md:w-11 py-1 font-bold">{v.byRank ? "Rank" : "#"}</th>
            <th className="py-1 font-bold text-left">Team</th>
            {v.byRank && <th className="w-[58px] md:w-16 py-1 font-bold">Record</th>}
            <th className="w-[62px] md:w-[66px] py-1 font-bold">EPA</th>
          </tr>
        </thead>
        <tbody>{v.rows.map(line)}</tbody>
        {v.extra.length > 0 && (
          <tfoot className="border-t-2 border-dashed border-gray-300">{v.extra.map(line)}</tfoot>
        )}
      </table>
    </>
  );
}

export function EventCardBody({
  e,
  live,
  year,
  now,
  followTeams,
}: {
  e: HomeListingEvent;
  live: HomeLiveEvent | null;
  year: number;
  now: Date;
  followTeams: number[];
}) {
  const names: { [t: number]: string } = {};
  e.teams.forEach(([t, n]) => (names[t] = n));
  const stage = live?.stage ?? "not_started";
  const { results, pending } = selectRecent(live?.recent ?? []);
  const upcoming = (live?.upcoming ?? [])
    .slice()
    .sort((a, b) => (a.predicted_time ?? a.time) - (b.predicted_time ?? b.time))
    .slice(0, 3);
  const next = nextView(live, now.getTime() / 1000);

  let up: React.ReactNode;
  let upTitle = "Upcoming matches";
  if (stage === "finished") {
    upTitle = "Winner";
    up = live?.champion ? (
      <div className="text-sm">
        <div className="font-bold mb-1">{live.champion.name}</div>
        {live.champion.teams.map((t) => (
          <div key={t} className="h-[30px] flex items-center">
            <TeamCell team={t} name={names[t] ?? ""} year={year} />
          </div>
        ))}
      </div>
    ) : null;
  } else if (stage === "selection") {
    up = next ? <Note>{next.text}</Note> : null;
  } else if (!upcoming.length) {
    up = stage === "not_started" ? <Note>Schedule not posted yet</Note> : null;
  } else {
    const t = upcoming[0].predicted_time ?? upcoming[0].time;
    up = (
      <>
        {next?.brk && <Note tone="break">Break until about {clock(t)}</Note>}
        <Matches rows={upcoming} />
      </>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5 md:gap-5 px-3 md:px-4 pt-2.5 md:pt-3 pb-3">
      <div className="min-w-0">
        <SectionTitle>Recent matches</SectionTitle>
        {results.length ? (
          <>
            <Matches rows={results} />
            {pending.map((m) => (
              <div key={m.key} className="flex justify-between border-x-2 border-b-2 border-gray-300 px-2 py-1 text-[13px] italic text-gray-500">
                <span className="not-italic text-blue-600">{m.name}</span>
                <span>result not in yet</span>
              </div>
            ))}
          </>
        ) : (
          <Note>No matches yet</Note>
        )}
      </div>
      <div className="min-w-0">
        {up && (
          <>
            <SectionTitle>{upTitle}</SectionTitle>
            {up}
          </>
        )}
      </div>
      <div className="min-w-0">
        <Top8 live={live} names={names} year={year} followTeams={followTeams} />
      </div>
    </div>
  );
}

export function EventList({
  order,
  isOpen,
  events,
  live,
  year,
  now,
  today,
  followTeams,
  dataKey,
  liveFailed,
  liveLine,
}: {
  order: string[];
  isOpen: (key: string) => boolean;
  events: { [key: string]: HomeListingEvent };
  live: { [key: string]: HomeLiveEvent };
  year: number;
  now: Date;
  today: string;
  followTeams: number[];
  // Changes with each new copy of the two files: a part that could not be drawn is tried again.
  dataKey: string;
  // The live file could not be read: the rows keep the listing's parts, and one status
  // line stands in place of their live parts, reported with the file it stands for.
  liveFailed: boolean;
  liveLine: StatusLineOf | null;
}) {
  const [teamInput, setTeamInput] = useState("");
  const addTeam = () => {
    const t = Number(teamInput.replace(/[^0-9]/g, ""));
    if (t > 0 && !followTeams.includes(t)) followActions.toggleTeam(t);
    setTeamInput("");
  };
  return (
    <div className="border border-gray-200 rounded">
      <div className="flex flex-wrap justify-end items-center gap-2 px-2.5 md:px-3 py-2 border-b border-gray-200">
        {followTeams.map((t) => (
          <span
            key={t}
            className="inline-flex items-center h-7 pl-2.5 pr-0.5 rounded-full border border-yellow-500 bg-yellow-50 text-yellow-900 text-sm whitespace-nowrap"
          >
            {t}
            <button
              type="button"
              aria-label={`Unfollow team ${t}`}
              title="Unfollow"
              onClick={() => followActions.toggleTeam(t)}
              className="w-[26px] h-[26px] rounded-full text-base leading-none text-yellow-800 hover:bg-yellow-200"
            >
              ×
            </button>
          </span>
        ))}
        <input
          type="text"
          inputMode="numeric"
          maxLength={5}
          placeholder="Team #"
          aria-label="Follow a team by number"
          value={teamInput}
          onChange={(ev) => setTeamInput(ev.target.value)}
          onKeyDown={(ev) => {
            if (ev.key === "Enter") addTeam();
          }}
          onBlur={() => teamInput && addTeam()}
          className="w-[88px] h-8 border border-gray-300 rounded px-2 text-sm text-gray-800 placeholder-gray-400"
        />
      </div>
      {liveFailed ? (
        <div className="border-b-2 border-gray-800">
          <MissingLine of={liveLine} />
        </div>
      ) : (
        <div className="hidden md:grid md:grid-cols-[16px_minmax(0,2.4fr)_minmax(0,1.2fr)_340px_minmax(0,1.5fr)_36px] gap-3 px-3 h-9 items-center text-[13px] font-bold border-b-2 border-gray-800">
          <span />
          <span>Event</span>
          <span>Progress</span>
          <span>Latest result</span>
          <span>Next</span>
          <span />
        </div>
      )}
      {order.map((k, i) => {
        // Without the live file a row has nothing to open into.
        const open = !liveFailed && isOpen(k);
        return (
          <section
            key={k}
            className={classnames(
              i === 0 ? "" : "border-t",
              open ? "border-blue-200 border-b" : "border-gray-200"
            )}
          >
            <Contain resetKey={dataKey}>
              <EventRow
                eventKey={k}
                e={events[k]}
                live={live[k] ?? null}
                open={open}
                now={now}
                today={today}
                onToggle={() => !liveFailed && followActions.setRow(k, !open)}
                liveFailed={liveFailed}
              />
            </Contain>
            {open && (
              <Contain resetKey={dataKey}>
                <EventCardBody
                  e={events[k]}
                  live={live[k] ?? null}
                  year={year}
                  now={now}
                  followTeams={followTeams}
                />
              </Contain>
            )}
          </section>
        );
      })}
    </div>
  );
}
