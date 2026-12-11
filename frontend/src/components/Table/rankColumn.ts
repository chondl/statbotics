// The # column (contract 5.8): a team's position in a table as sorted and filtered.
// Import-free, erasable TypeScript, tested by tests/rankColumn.test.mjs.
//
// Positions are computed over every row after the page's filters, in the order the
// table shows them, before paging and before the search box: paging shows a slice of
// them, and search narrows the rows without renumbering.

export const POSITION_TITLE = "Position in this list as sorted and filtered";

function sameValue(a: unknown, b: unknown): boolean {
  if (typeof a === "number" && typeof b === "number" && Number.isNaN(a) && Number.isNaN(b)) {
    return true;
  }
  return a === b;
}

// Positions for rows in the order shown. `values` are the sorted column's displayed
// values. With a sort, rows that show the same value share a position and the next
// one is skipped (competition ranking: 46, 47, 47, 49). Without a sort, 1, 2, 3.
export function positions(values: unknown[], sorted: boolean): number[] {
  const out: number[] = [];
  for (let i = 0; i < values.length; i++) {
    if (sorted && i > 0 && sameValue(values[i], values[i - 1])) {
      out.push(out[i - 1]);
    } else {
      out.push(i + 1);
    }
  }
  return out;
}

// Row object -> position, so a row keeps its number in any subset of the rows.
export function positionMap<T>(sortedRows: T[], pos: number[]): Map<T, number> {
  const map = new Map<T, number>();
  sortedRows.forEach((row, i) => map.set(row, pos[i]));
  return map;
}

// The table's search box: rows whose named columns contain the text, case ignored.
export function searchRows<T>(rows: T[], cols: string[], search: string): T[] {
  const needle = search.toLowerCase();
  if (!needle) return rows;
  return rows.filter((row) =>
    cols.some((col) => {
      const v = (row as any)?.[col];
      return v !== null && v !== undefined && v.toString().toLowerCase().includes(needle);
    })
  );
}

// CSV rows: # first, then the row's own fields, in the order given (the order shown).
export function csvRows<T extends object>(
  rows: T[],
  posOf: (row: T) => number | undefined
): Array<{ "#": number | string } & T> {
  return rows.map((row) => ({ "#": posOf(row) ?? "", ...row }));
}
