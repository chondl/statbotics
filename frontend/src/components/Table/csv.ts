// A table's CSV text, built when the visitor asks for the download.
// Import-free, erasable TypeScript, tested by tests/firstView.test.mjs.

function cell(value: unknown): string {
  let text: string;
  if (value === null || value === undefined) text = "";
  else if (typeof value === "object") text = JSON.stringify(value);
  else text = String(value);
  return `"${text.replace(/"/g, '""')}"`;
}

// `columns` are the row fields in their order; without them, every field of the rows in
// the order first seen. With `rankOf`, a first column "#" holds each row's position.
export function csvFor<T extends object>(
  rows: T[],
  columns?: string[],
  rankOf?: (row: T) => number | undefined
): string {
  if (rows.length === 0) return "";
  let keys = columns;
  if (!keys) {
    const seen = new Set<string>();
    for (const row of rows) for (const k of Object.keys(row)) seen.add(k);
    keys = Array.from(seen);
  }
  const header = rankOf ? ["#", ...keys] : keys;
  const lines = [header.map(cell).join(",")];
  for (const row of rows) {
    const values = keys.map((k) => (row as Record<string, unknown>)[k]);
    if (rankOf) values.unshift(rankOf(row) ?? "");
    lines.push(values.map(cell).join(","));
  }
  return lines.join("\n");
}
