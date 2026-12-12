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

// The tile color behind an icon: the placeholder for none or while its sheet image is not
// loaded (on its way, or failed), the dark tile for white icons, nothing otherwise.
export function iconTile(cell: { white: boolean } | null, notLoaded: boolean = false): string | null {
  if (!cell || notLoaded) return PLACEHOLDER_TILE;
  return cell.white ? DARK_TILE : null;
}

export type SheetLoad = "loading" | "loaded" | "failed";

// Whether each sheet image has loaded, probed once per sheet address for every icon on the
// page; icons subscribe to the result. A failure stands for retryMs, then the next icon
// that asks probes again. The probe comes in as an argument.
export function makeSheetProbes(deps: {
  probe: (url: string) => Promise<boolean>;
  now: () => number;
  retryMs: number;
}) {
  const states = new Map<string, { state: SheetLoad; at: number }>();
  const listeners = new Set<() => void>();
  const tell = () => listeners.forEach((fn) => fn());

  return {
    state(url: string): SheetLoad | undefined {
      return states.get(url)?.state;
    },
    ensure(url: string): void {
      const s = states.get(url);
      if (s && (s.state !== "failed" || deps.now() - s.at < deps.retryMs)) return;
      states.set(url, { state: "loading", at: deps.now() });
      deps
        .probe(url)
        .catch(() => false)
        .then((ok) => {
          states.set(url, { state: ok ? "loaded" : "failed", at: deps.now() });
          tell();
        });
    },
    subscribe(fn: () => void): () => void {
      listeners.add(fn);
      return () => {
        listeners.delete(fn);
      };
    },
  };
}

type Rect = { sx: number; sy: number; sw: number; sh: number };
type Ctx2d = { drawImage(image: unknown, ...coords: number[]): void };
type BlobCanvas = { getContext(kind: "2d"): Ctx2d | null };

// Crops one cell of a decoded sheet into a PNG and gives its object address. It draws on
// an OffscreenCanvas where the browser has one, and on an ordinary canvas element
// otherwise. The browser's globals come in as arguments.
export function makeCrop(env: {
  OffscreenCanvas?: new (w: number, h: number) => BlobCanvas & {
    convertToBlob(options: { type: string }): Promise<Blob>;
  };
  document: { createElement(tag: "canvas"): unknown } | null;
  createObjectURL: (blob: Blob) => string;
}): (sheet: unknown, r: Rect) => Promise<string> {
  return async (sheet, r) => {
    const draw = (canvas: BlobCanvas) => {
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("no 2d canvas");
      ctx.drawImage(sheet, r.sx, r.sy, r.sw, r.sh, 0, 0, r.sw, r.sh);
    };
    if (env.OffscreenCanvas) {
      const canvas = new env.OffscreenCanvas(r.sw, r.sh);
      draw(canvas);
      return env.createObjectURL(await canvas.convertToBlob({ type: "image/png" }));
    }
    if (!env.document) throw new Error("no canvas");
    const canvas = env.document.createElement("canvas") as BlobCanvas & {
      width: number;
      height: number;
      toBlob(cb: (blob: Blob | null) => void, type: string): void;
    };
    canvas.width = r.sw;
    canvas.height = r.sh;
    draw(canvas);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("the canvas gave no image");
    return env.createObjectURL(blob);
  };
}

// One image address per team for the bubble charts, whose markers need an image each.
// Each cell is cropped once for the visit. A sheet is read and decoded when a cell of it
// is needed and released once no crop of it is pending (the browser's cache keeps the
// image for a later crop); a sheet that cannot be read gives no icons for its teams and is
// read again by a call after retryMs. The reads, the decoding, the cropping and the
// release come in as arguments.
export function makeIconImages<B>(deps: {
  loadIndex: (year: number, start: number) => Promise<SheetIndex | null>;
  partStart: (team: number) => number;
  readSheet: (sheet: string) => Promise<Blob | null>;
  decode: (blob: Blob) => Promise<B>;
  crop: (bitmap: B, rect: Rect) => Promise<string>;
  release: (bitmap: B) => void;
  now: () => number;
  retryMs: number;
}) {
  const sheets = new Map<string, Promise<B | null>>();
  // Crops waiting on or using each sheet's decoded image.
  const pending = new Map<string, number>();
  const failedAt = new Map<string, number>();
  const cells = new Map<string, Promise<string | null>>();

  function doneWith(sheet: string, bitmap: B | null) {
    const left = (pending.get(sheet) ?? 1) - 1;
    if (left > 0) {
      pending.set(sheet, left);
      return;
    }
    pending.delete(sheet);
    if (bitmap === null) return;
    sheets.delete(sheet);
    try {
      deps.release(bitmap);
    } catch (e) {
      // A bitmap that cannot be closed is left to the garbage collector.
    }
  }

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
      pending.set(cell.sheet, (pending.get(cell.sheet) ?? 0) + 1);
      p = bitmapOf(cell.sheet).then(async (bitmap) => {
        let url: string | null = null;
        try {
          url = bitmap === null ? null : await deps.crop(bitmap, cropRect(cell));
        } catch (e) {
          url = null;
        }
        doneWith(cell.sheet, bitmap);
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
