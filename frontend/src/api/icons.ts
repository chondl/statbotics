import { SheetIndex, makeCrop, makeIconImages, makeSheetProbes } from "../components/teamIconLookup";
import { RETRY_FAILED_MS, makePartCache } from "./core/failedReads";
import { paths } from "./core/paths";
import { teamPartStart } from "./core/teamParts";
import { iconSheetUrl, probeImage, readFixed, readImageBlob } from "./storage";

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

// The bubble charts' markers: the browser decodes a sheet when cells of it are needed,
// each needed cell is cropped into its own small image kept for the visit, and the decoded
// sheet is closed once its crops are done. No icon is decompressed in script.
const images = makeIconImages<ImageBitmap>({
  loadIndex: loadSheetIndex,
  partStart: teamPartStart,
  readSheet: (sheet) => readImageBlob(iconSheetUrl(sheet)),
  decode: (blob) => createImageBitmap(blob),
  crop: (bitmap, r) =>
    makeCrop({
      OffscreenCanvas: typeof OffscreenCanvas === "undefined" ? undefined : (OffscreenCanvas as any),
      document: typeof document === "undefined" ? null : document,
      createObjectURL: (blob) => URL.createObjectURL(blob),
    })(bitmap, r),
  release: (bitmap) => bitmap.close(),
  now: () => Date.now(),
  retryMs: RETRY_FAILED_MS,
});

// Each sheet image's load, probed once per address for every icon on the page.
export const sheetProbes = makeSheetProbes({
  probe: probeImage,
  now: () => Date.now(),
  retryMs: RETRY_FAILED_MS,
});

// One image address per team that has an icon; teams without one are left out.
export function iconImageUrls(year: number, teams: number[]): Promise<Map<number, string>> {
  return images.urls(year, teams);
}
