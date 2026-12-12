// Team icons: finding one team's cell in a season's icon sheet, the CSS that draws it,
// the rectangle the bubble charts crop, and the tile drawn behind it. Import-free,
// erasable TypeScript, tested by tests/teamIcons.test.mjs and tests/bubbleIcons.test.mjs.
// The sheet index and sheet shapes are those of the interface contract, section 3.1.

// One season's and one team part's sheet index: each team with an icon maps to
// [slot, white], its cell in the sheet and whether the icon is drawn in white.
export type SheetIndex = {
  year: number;
  start: number;
  size: number;
  cols: number;
  sheet: string;
  teams: Record<string, [number, 0 | 1]>;
};

// One team's cell in a sheet.
export type IconCell = {
  sheet: string;
  col: number;
  row: number;
  cols: number;
  size: number;
  white: boolean;
};

// An icon image's address and whether it is drawn in white (the bubble charts).
export type IconEntry = { icon: string; white: boolean };

// The "Show team icons" setting of both bubble charts.
export const SHOW_TEAM_ICONS_KEY = "statbotics.showTeamIcons.v1";

// Behind an avatar drawn in white.
export const DARK_TILE = "#4b5563";
// A team with no icon, or before its sheet index arrives.
export const PLACEHOLDER_TILE = "#f3f4f6";

const isCount = (n: unknown): n is number => typeof n === "number" && Number.isInteger(n) && n >= 0;

// The team's cell; the key is the team number (a second robot's packed id). Null when
// there is no index, no entry, or an entry that does not name a cell.
export function iconCell(index: SheetIndex | null | undefined, team: number): IconCell | null {
  if (!index || !index.teams || !isCount(index.cols) || index.cols === 0) return null;
  const entry = index.teams[String(team)];
  if (!Array.isArray(entry) || !isCount(entry[0])) return null;
  const slot = entry[0];
  return {
    sheet: index.sheet,
    col: slot % index.cols,
    row: Math.floor(slot / index.cols),
    cols: index.cols,
    size: index.size,
    white: entry[1] === 1,
  };
}

// The CSS that shows the cell in a box of displayPx by displayPx: the whole sheet scaled
// so one cell is the box, shifted so the cell sits in it.
export function cellStyle(
  cell: IconCell,
  sheetUrl: string,
  displayPx: number
): { backgroundImage: string; backgroundSize: string; backgroundPosition: string } {
  return {
    backgroundImage: `url("${sheetUrl}")`,
    backgroundSize: `${cell.cols * displayPx}px auto`,
    backgroundPosition: `${-cell.col * displayPx}px ${-cell.row * displayPx}px`,
  };
}

// The cell's rectangle in the sheet's own pixels.
export function cropRect(cell: IconCell): { sx: number; sy: number; sw: number; sh: number } {
  return { sx: cell.col * cell.size, sy: cell.row * cell.size, sw: cell.size, sh: cell.size };
}

// The tile color behind an icon: the dark tile for white icons, the placeholder for
// none, nothing otherwise.
export function iconTile(cell: { white: boolean } | null): string | null {
  if (!cell) return PLACEHOLDER_TILE;
  return cell.white ? DARK_TILE : null;
}

// One image address per team for the bubble charts, whose markers need an image each.
// Each sheet is read and decoded once and each cell cropped once for the visit; a sheet
// that cannot be read gives no icons for its teams and is read again by a call after
// retryMs. The reads, the decoding and the cropping come in as arguments.
export function makeIconImages<B>(deps: {
  loadIndex: (year: number, start: number) => Promise<SheetIndex | null>;
  partStart: (team: number) => number;
  readSheet: (sheet: string) => Promise<Blob | null>;
  decode: (blob: Blob) => Promise<B>;
  crop: (bitmap: B, rect: { sx: number; sy: number; sw: number; sh: number }) => Promise<string>;
  now: () => number;
  retryMs: number;
}) {
  const sheets = new Map<string, Promise<B | null>>();
  const failedAt = new Map<string, number>();
  const cells = new Map<string, Promise<string | null>>();

  function bitmapOf(sheet: string): Promise<B | null> {
    const failed = failedAt.get(sheet);
    if (failed !== undefined && deps.now() - failed < deps.retryMs) return Promise.resolve(null);
    let p = sheets.get(sheet);
    if (!p) {
      p = deps
        .readSheet(sheet)
        .then((blob) => (blob ? deps.decode(blob) : null))
        .catch(() => null)
        .then((bitmap) => {
          if (bitmap === null) {
            sheets.delete(sheet);
            failedAt.set(sheet, deps.now());
          } else {
            failedAt.delete(sheet);
          }
          return bitmap;
        });
      sheets.set(sheet, p);
    }
    return p;
  }

  function urlOf(cell: IconCell): Promise<string | null> {
    const key = `${cell.sheet}#${cell.col},${cell.row}`;
    let p = cells.get(key);
    if (!p) {
      p = bitmapOf(cell.sheet)
        .then((bitmap) => (bitmap === null ? null : deps.crop(bitmap, cropRect(cell))))
        .catch(() => null)
        .then((url) => {
          if (url === null) cells.delete(key);
          return url;
        });
      cells.set(key, p);
    }
    return p;
  }

  return {
    async urls(year: number, teams: number[]): Promise<Map<number, string>> {
      const starts = Array.from(new Set(teams.map(deps.partStart)));
      const indexes = new Map<number, SheetIndex | null>();
      await Promise.all(
        starts.map(async (start) => {
          indexes.set(start, await deps.loadIndex(year, start).catch(() => null));
        })
      );
      const out = new Map<number, string>();
      await Promise.all(
        teams.map(async (team) => {
          const cell = iconCell(indexes.get(deps.partStart(team)), team);
          if (!cell) return;
          const url = await urlOf(cell);
          if (url !== null) out.set(team, url);
        })
      );
      return out;
    },
  };
}

// The team behind a search option: "/team/254" in the header search, a bare team
// number on the Compare page; null for an event.
export function teamOfOption(value: unknown): number | null {
  if (typeof value === "number") return Number.isInteger(value) && value > 0 ? value : null;
  if (typeof value !== "string") return null;
  const m = /^(?:\/team\/)?(\d+)$/.exec(value);
  return m ? Number(m[1]) : null;
}

// The stored setting: on unless it is the JSON value false.
export function showTeamIcons(stored: unknown): boolean {
  return stored !== false;
}
