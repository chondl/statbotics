"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { DebounceInput } from "react-debounce-input";
import { MdAdd, MdClose, MdCloudDownload, MdColorLens, MdRemove, MdSearch } from "react-icons/md";

import {
  ColumnDef,
  SortingState,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
} from "@tanstack/react-table";

import { classnames } from "../../utils";
import Table from "./Table";
import { isRPColumn } from "./colorLevels";
import { csvFor, saveText } from "./csv";
import { POSITION_TITLE, positionMap, positions, searchRows } from "./rankColumn";
import { TableKey } from "./shared";

// An action in the table that needs every row, while the table holds only the first ones.
export type TableAction = "sort" | "search" | "page" | "csv";

// Starts a download of `text` as the file `filename`.
function saveCsv(text: string, filename: string) {
  saveText(text, filename, {
    makeBlob: (t) => new Blob(["﻿", t], { type: "text/csv;charset=utf-8" }),
    makeUrl: (blob) => URL.createObjectURL(blob as Blob),
    revokeUrl: (url) => URL.revokeObjectURL(url),
    makeLink: () => document.createElement("a"),
    attach: (a) => document.body.appendChild(a),
    later: (fn, ms) => window.setTimeout(fn, ms),
  });
}

// The # column: a display column reading each row's position from `posMap`.
const positionColumn = (posMap: Map<any, number>): ColumnDef<any, any> => ({
  id: "position",
  enableSorting: false,
  header: () => (
    <span className="font-normal text-gray-500" title={POSITION_TITLE}>
      #
    </span>
  ),
  cell: (info) => (
    <div className="w-6 md:w-8 mx-auto text-xs text-gray-500">{posMap.get(info.row.original)}</div>
  ),
});

// Puts the # column first; in a table with column groups, first in the first group.
const withPositionColumn = (
  columns: ColumnDef<any, any>[],
  posMap: Map<any, number>
): ColumnDef<any, any>[] => {
  const first: any = columns[0];
  if (first && Array.isArray(first.columns)) {
    return [{ ...first, columns: [positionColumn(posMap), ...first.columns] }, ...columns.slice(1)];
  }
  return [positionColumn(posMap), ...columns];
};

const InsightsTable = ({
  title,
  data,
  columns,
  detailedData = [],
  detailedColumns = [],
  searchCols,
  csvFilename,
  toggleDisableHighlight,
  includeKey = true,
  rankColumn = false,
  rowsPerPage,
  help,
  morePages = false,
  onAction,
}: {
  title: string;
  data: any[];
  columns: ColumnDef<any, any>[];
  detailedData?: any[];
  detailedColumns?: ColumnDef<any, any>[];
  searchCols: string[];
  csvFilename: string;
  toggleDisableHighlight?: () => void;
  includeKey?: boolean;
  // The # column (contract 5.8).
  rankColumn?: boolean;
  rowsPerPage?: number;
  // The help button, drawn at the right end of the title bar (contract 5.2).
  help?: React.ReactNode;
  // `data` is the first rows of a longer list: paging offers a page past them.
  morePages?: boolean;
  // Given while `data` is only the first rows: hears each action that needs every row.
  // The table acts on the rows it has; a CSV asked for waits until `onAction` is no
  // longer given (every row has arrived).
  onAction?: (action: TableAction) => void;
}) => {
  const [showSearch, setShowSearch] = useState(false);
  const [search, setSearchState] = useState("");
  const [sorting, setSortingState] = useState<SortingState>([]);
  const [csvWanted, setCsvWanted] = useState(false);

  const setSearch = (text: string) => {
    if (text) onAction?.("search");
    setSearchState(text);
  };
  const setSorting: typeof setSortingState = (next) => {
    onAction?.("sort");
    setSortingState(next);
  };

  const [expanded, setExpanded] = useState(false);

  const expandable = detailedData?.length > 0;
  const currData = expanded ? detailedData : data;
  const currColumns = expanded ? detailedColumns : columns;

  const toggleExpanded = () => {
    setSortingState([]);
    setExpanded(!expanded);
  };

  // Every row after the page's filters, in the order the table shows them (the same
  // columns and sort as the table, before the search box and paging).
  const sortedTable = useReactTable({
    data: currData,
    columns: currColumns,
    state: { sorting },
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });
  const sortedRows = sortedTable.getSortedRowModel().rows;
  const sortId = sorting[0]?.id;

  const { sortedData, posMap } = useMemo(() => {
    const rows = sortedRows.map((row) => row.original);
    const values = sortId ? sortedRows.map((row) => row.getValue(sortId)) : rows;
    return { sortedData: rows, posMap: positionMap(rows, positions(values, !!sortId)) };
  }, [sortedRows, sortId]);

  const filteredData = searchRows(currData, searchCols, search);

  // The CSV is built only here, when the visitor asks for it: the rows shown, in the
  // order shown.
  const downloadCsv = () => {
    const shown = new Set(filteredData);
    const ordered = sortedData.filter((row) => shown.has(row));
    saveCsv(
      csvFor(ordered, undefined, rankColumn ? (row) => posMap.get(row) : undefined),
      csvFilename
    );
  };

  const onDownload = () => {
    if (onAction) {
      onAction("csv");
      setCsvWanted(true);
    } else {
      downloadCsv();
    }
  };

  // A CSV asked for while only the first rows were here is made once every row is.
  const downloadRef = useRef(downloadCsv);
  downloadRef.current = downloadCsv;
  useEffect(() => {
    if (csvWanted && !onAction) {
      setCsvWanted(false);
      downloadRef.current();
    }
  }, [csvWanted, onAction]);

  const tableColumns = useMemo(
    () => (rankColumn ? withPositionColumn(currColumns, posMap) : currColumns),
    [rankColumn, currColumns, posMap]
  );

  const headerClassName = () => "border-b-2 border-gray-800";

  const headerCellClassName = (header: any) => classnames("px-1 md:px-2 py-2");

  const rowClassName = (row: any) =>
    classnames(
      "text-center h-14 md:hover:bg-blue-100",
      row?.original?.next_event_key && row?.original?.record === "0-0-0" && "bg-yellow-50", // teams page
      row?.original?.first_event && row?.original?.rank === -1 && "bg-yellow-50" // event page
    );

  const cellClassName = (cell: any) => classnames("py-2");

  return (
    <div className="w-full md:w-fit md:max-w-full text-sm mb-4">
      <div className="w-full px-2 py-1 flex items-center justify-center">
        <div className="flex-grow">
          {showSearch ? (
            <div className="flex">
              <DebounceInput
                minLength={2}
                debounceTimeout={300}
                className="w-36 md:w-60 p-2 relative rounded text-sm border-[2px] border-inputBlue focus:outline-none"
                placeholder="Search"
                onChange={(e) => setSearch(e.target.value)}
              />
              <MdClose
                className="hover_icon ml-2"
                onClick={() => {
                  setSearch("");
                  setShowSearch(!showSearch);
                }}
              />
            </div>
          ) : (
            <div className="text-lg text-gray-800">{title}</div>
          )}
        </div>
        <div className="tooltip" data-tip="Search">
          <MdSearch className="hover_icon ml-2" onClick={() => setShowSearch(!showSearch)} />
        </div>
        {toggleDisableHighlight && (
          <div className="tooltip" data-tip="Toggle Highlight">
            <MdColorLens className="hover_icon ml-2" onClick={toggleDisableHighlight} />
          </div>
        )}
        <div className="tooltip" data-tip="Download CSV">
          <MdCloudDownload className="hover_icon ml-2" onClick={onDownload} />
        </div>
        {expandable && (
          <div className="tooltip" data-tip={expanded ? "Shrink" : "Expand"}>
            <MdAdd
              className="hover_icon ml-2"
              onClick={toggleExpanded}
              style={{ display: expanded ? "none" : "block" }}
            />
            <MdRemove
              className="hover_icon ml-2"
              onClick={toggleExpanded}
              style={{ display: expanded ? "block" : "none" }}
            />
          </div>
        )}
        {help && <div className="ml-2 flex items-center">{help}</div>}
      </div>
      <div className="h-2" />
      <div className="overflow-x-scroll overflow-y-hidden scrollbar-hide">
        <Table
          data={filteredData}
          columns={tableColumns}
          paginate={true}
          rowsPerPage={rowsPerPage}
          headerClassName={headerClassName}
          headerCellClassName={headerCellClassName}
          rowClassName={rowClassName}
          cellClassName={cellClassName}
          sorting={sorting}
          setSorting={setSorting}
          morePages={morePages}
          onPagePast={onAction ? () => onAction("page") : undefined}
        />
      </div>
      {includeKey && (
        <TableKey rp={sortedTable.getAllLeafColumns().some((c) => isRPColumn(c.id))} />
      )}
    </div>
  );
};

export default InsightsTable;
