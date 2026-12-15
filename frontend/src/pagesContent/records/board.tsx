// One Records board: its title line (title, the side or part switch, Show More and the
// help button), its rows, and the line under them; or the edge line in place of the rows.
import React, { useEffect, useState } from "react";

import HelpButton from "../../components/Help/HelpButton";
import { classnames } from "../../utils";
import { Board } from "./boards";
import {
  Params,
  edgeLine,
  eventBoardRows,
  partsFor,
  showingLine,
  showMoreOffered,
  teamBoardRows,
  variantOf,
  visibleCount,
} from "./logic";
import { EventBoardRows, MatchBoardRows, MatchRecord, TeamBoardRows, partLabel } from "./rows";

// What was read for the board: a season's record file (or All time's), or the server's
// `records` for a filtered match board (no `played`, no `breakdown`).
export type BoardData = { kind: "file"; file: any } | { kind: "server"; records: { [board: string]: MatchRecord[] } };

function Switch({
  options,
  value,
  onChoose,
}: {
  options: { value: string; label: string }[];
  value: string;
  onChoose: (v: string) => void;
}) {
  return (
    <div className="w-full md:w-auto order-3 md:order-none flex flex-wrap border border-blue-500 rounded overflow-hidden">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          onClick={() => onChoose(o.value)}
          className={classnames(
            "flex-1 md:flex-none h-9 px-3 text-sm whitespace-nowrap",
            o.value === value ? "bg-blue-500 text-white" : "text-blue-500 hover:bg-blue-50"
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export default function BoardView({
  board,
  params,
  data,
  onSwitch,
}: {
  board: Board;
  params: Params;
  data: BoardData;
  onSwitch: (key: "side" | "part", value: string) => void;
}) {
  const [more, setMore] = useState(false);
  const viewKey = JSON.stringify(params) + board.key;
  useEffect(() => setMore(false), [viewKey]);

  const year = params.year;
  const file = data.kind === "file" ? data.file : null;
  const breakdown: boolean = file && typeof file.breakdown === "boolean" ? file.breakdown : true;
  const variant = variantOf(board, params, breakdown);

  let body: React.ReactNode;
  // held: the rows the board can show (Show More shows them all); total: the "of" of its line.
  let held = 0;
  let total = 0;
  let edge: string | null = null;
  const notOffered =
    board.needsBreakdown &&
    ((file !== null && file.breakdown === false) || (data.kind === "server" && !(board.key in data.records)));

  if (notOffered) {
    body = null;
  } else if (board.group === "match") {
    const boards = data.kind === "file" ? data.file.boards : data.records;
    const rows: MatchRecord[] | undefined = boards[board.key];
    if (!Array.isArray(rows)) throw new Error(`records: no board ${board.key} in what was read`);
    held = total = Math.min(rows.length, 30);
    if (file) edge = edgeLine(file, board, total, year);
    body = <MatchBoardRows board={board} rows={rows.slice(0, visibleCount(board, held, more))} year={year} />;
  } else if (board.group === "team") {
    const got = teamBoardRows(file, board, variant, params);
    held = got.rows.length;
    total = got.total;
    edge = edgeLine(file, board, got.qualifying, year);
    body = (
      <TeamBoardRows board={board} variant={variant} rows={got.rows.slice(0, visibleCount(board, held, more))} year={year} file={file} />
    );
  } else {
    const got = eventBoardRows<any>(file, board, variant, params);
    held = total = got.total;
    edge = edgeLine(file, board, total, year);
    body = (
      <EventBoardRows
        board={board}
        variant={variant}
        rows={got.rows.slice(0, visibleCount(board, held, more))}
        year={year as number}
        file={file}
      />
    );
  }

  const parts = board.switch === "part" && year !== "all" ? partsFor(year, breakdown) : [];
  const shown = visibleCount(board, held, more);

  return (
    <div className="w-full">
      <div className="flex flex-wrap items-center gap-2.5 md:gap-4 mt-4 mb-3">
        <h2 className="text-xl md:text-2xl font-bold">{board.title}</h2>
        {board.switch === "side" && (
          <Switch
            options={[
              { value: "above", label: "Above expectation" },
              { value: "below", label: "Below expectation" },
            ]}
            value={params.side}
            onChoose={(v) => onSwitch("side", v)}
          />
        )}
        {parts.length > 0 && (
          <Switch
            options={parts.map((p) => ({ value: p, label: partLabel(p, year as number) }))}
            value={params.part ?? "auto"}
            onChoose={(v) => onSwitch("part", v)}
          />
        )}
        {!edge && !notOffered && showMoreOffered(board, held) && (
          <button
            type="button"
            className="hidden md:inline-flex h-9 px-3 items-center rounded bg-blue-500 hover:bg-blue-600 text-white text-sm font-bold"
            onClick={() => setMore(!more)}
          >
            {more ? "Show Less" : "Show More"}
          </button>
        )}
        <div className="ml-auto">
          <HelpButton panel={board.panel} />
        </div>
      </div>
      {notOffered ? (
        <div className="w-full text-center text-gray-600 my-8">
          {board.title} needs a score breakdown, which {year} does not have.
        </div>
      ) : edge ? (
        <div className="w-full text-center text-gray-600 my-8" data-records-edge>
          {edge}
        </div>
      ) : (
        <>
          {body}
          {showMoreOffered(board, held) && (
            <button
              type="button"
              className="md:hidden w-full h-11 mt-3 rounded bg-blue-500 hover:bg-blue-600 text-white text-sm font-bold"
              onClick={() => setMore(!more)}
            >
              {more ? "Show Less" : "Show More"}
            </button>
          )}
          <p className="text-sm text-gray-600 mt-3">{showingLine(shown, total)}</p>
        </>
      )}
    </div>
  );
}
