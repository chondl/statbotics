"use client";

import React, { useMemo, useState } from "react";
import { CSVLink } from "react-csv";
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
import { POSITION_TITLE, csvRows, positionMap, positions, searchRows } from "./rankColumn";
import { TableKey } from "./shared";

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
}) => {
  const [showSearch, setShowSearch] = useState(false);
  const [search, setSearch] = useState("");
  const [sorting, setSorting] = useState<SortingState>([]);

  const [expanded, setExpanded] = useState(false);

  const expandable = detailedData?.length > 0;
  const currData = expanded ? detailedData : data;
  const currColumns = expanded ? detailedColumns : columns;

  const toggleExpanded = () => {
    setSorting([]);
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

  const csvData = useMemo(() => {
    const shown = new Set(filteredData);
    const ordered = sortedData.filter((row) => shown.has(row));
    return rankColumn ? csvRows(ordered, (row) => posMap.get(row)) : ordered;
  }, [filteredData, sortedData, posMap, rankColumn]);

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
          <CSVLink data={csvData} filename={csvFilename}>
            <MdCloudDownload className="hover_icon ml-2" />
          </CSVLink>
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
        />
      </div>
      {includeKey && (
        <TableKey rp={sortedTable.getAllLeafColumns().some((c) => isRPColumn(c.id))} />
      )}
    </div>
  );
};

export default InsightsTable;
