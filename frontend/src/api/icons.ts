import { SheetIndex, makeIconImages } from "../components/teamIconLookup";
import { RETRY_FAILED_MS, makePartCache } from "./core/failedReads";
import { paths } from "./core/paths";
import { teamPartStart } from "./core/teamParts";
import { iconSheetUrl, readFixed, readImageBlob } from "./storage";

// Sheet indexes kept in memory for the visit. The browser's own cache keeps them for a
// day (Cache-Control max-age=86400) and the sheets for a year, so a new visit reads them
// without downloading. An index that cannot be read gives null (placeholders) and is
// read again by a load after RETRY_FAILED_MS, so paging through a table does not ask
// again at once, and one dropped connection does not leave placeholders until a reload.
const indexes = makePartCache<SheetIndex>({
  read: async (key) => {
    const [year, start] = key.split("/").map(Number);
    const result = await readFixed<SheetIndex>(paths.iconSheetIndex(year, start));
    return result.status === "ok" ? result.data : null;
  },
  now: () => Date.now(),
  retryMs: RETRY_FAILED_MS,
});

const keyOf = (year: number, start: number) => `${year}/${start}`;

// The index if it has already arrived (or null when it was read and missing); undefined
// while it has not been read. Lets a component draw a loaded icon on its first render.
export function peekSheetIndex(year: number, start: number): SheetIndex | null | undefined {
  return indexes.peek(keyOf(year, start));
}

// Loads one sheet index. Never throws: an index that cannot be read gives null.
export function loadSheetIndex(year: number, start: number): Promise<SheetIndex | null> {
  return indexes.load(keyOf(year, start));
}

// The bubble charts' markers: the browser decodes each sheet once and each needed cell is
// cropped into its own small image, kept for the visit. No icon is decompressed in script.
const images = makeIconImages<ImageBitmap>({
  loadIndex: loadSheetIndex,
  partStart: teamPartStart,
  readSheet: (sheet) => readImageBlob(iconSheetUrl(sheet)),
  decode: (blob) => createImageBitmap(blob),
  crop: async (bitmap, r) => {
    const cell = await createImageBitmap(bitmap, r.sx, r.sy, r.sw, r.sh);
    // TypeScript 4.9's DOM types lack convertToBlob and type the 2d context loosely.
    const canvas = new OffscreenCanvas(r.sw, r.sh) as OffscreenCanvas & {
      convertToBlob(options: { type: string }): Promise<Blob>;
    };
    const ctx = canvas.getContext("2d") as OffscreenCanvasRenderingContext2D | null;
    if (!ctx) throw new Error("no 2d canvas");
    ctx.drawImage(cell, 0, 0);
    cell.close();
    return URL.createObjectURL(await canvas.convertToBlob({ type: "image/png" }));
  },
  now: () => Date.now(),
  retryMs: RETRY_FAILED_MS,
});

// One image address per team that has an icon; teams without one are left out.
export function iconImageUrls(year: number, teams: number[]): Promise<Map<number, string>> {
  return images.urls(year, teams);
}
