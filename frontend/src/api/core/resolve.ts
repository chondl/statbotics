// Resolving a prepared file's logical path to a URL in the bucket (contract 3.4).
// Import-free, erasable TypeScript: dependencies come in as arguments.

// The index, `manifest.bin` (schema 2).
export type ManifestJson = {
  schema?: number;
  cycle?: string;
  hist_epoch?: number;
  hist_epochs?: { [year: string]: number };
  trailing_year?: number | null;
  // The window [from, until) in ms of each trailing-season event whose window has not
  // ended, while the trailing season is live (leftover 5.2).
  trailing_windows?: { [eventKey: string]: [number, number] };
  chain_pending?: boolean;
  blobs?: { [logicalPath: string]: string };
  team_parts?: { [start: string]: string };
};

// A team part file, `v2/manifest/teams/{start}.{hash}`.
export type TeamPart = {
  start: number;
  end: number | null;
  blobs: { [logicalPath: string]: string };
};

export type ResolveDeps = {
  bucketUrl: string;
  currYear: number;
  yearFromPath: (path: string) => number | null;
};

export type Resolved =
  | { kind: "url"; url: string }
  | { kind: "need_part"; start: number }
  | { kind: "missing" };

// Paths whose URL is the path itself ("fixed" in the declared list). `team_to_events/` is
// another season's file (`team_to_events/{year}`); the current season's `team_to_events`
// (no slash) resolves through the index.
const FIXED_PREFIXES = ["home/", "icons/", "icon_sheets/", "records/", "team_to_events/", "event_places/"];

export function isFixedPath(path: string): boolean {
  return FIXED_PREFIXES.some((p) => path.startsWith(p));
}

// The key of a file's live copy without ".bin": fixed paths are unchanged, every other
// path is "live/" + path (contract 1, 4.2).
export function liveKey(path: string): string {
  return isFixedPath(path) ? path : `live/${path}`;
}

export function keyUrl(bucketUrl: string, key: string): string {
  return `${bucketUrl}/${key}.bin`;
}

// The start of the part holding `team/{num}…`, from the index's own part list:
// the largest start not above num % 65536.
export function partStartFor(path: string, manifest: ManifestJson): number | null {
  const m = /^team\/(\d+)/.exec(path);
  if (!m || !manifest.team_parts) return null;
  const n = parseInt(m[1], 10) % 65536;
  let best: number | null = null;
  for (const k of Object.keys(manifest.team_parts)) {
    const s = parseInt(k, 10);
    if (s <= n && (best === null || s > best)) best = s;
  }
  return best;
}

export function resolvePath(
  path: string,
  manifest: ManifestJson | null,
  part: TeamPart | null,
  deps: ResolveDeps
): Resolved {
  if (isFixedPath(path)) {
    return { kind: "url", url: keyUrl(deps.bucketUrl, path) };
  }
  if (!manifest) return { kind: "missing" };

  const year = deps.yearFromPath(path);
  const live =
    year === null ||
    year === deps.currYear ||
    (manifest.trailing_year != null && year === manifest.trailing_year);
  if (!live) {
    // Every index names its epoch (F6.2); without it a past season has no address.
    if (typeof manifest.hist_epoch !== "number") return { kind: "missing" };
    const epoch = Math.max(manifest.hist_epochs?.[String(year)] ?? 0, manifest.hist_epoch);
    return { kind: "url", url: keyUrl(deps.bucketUrl, `hist/${epoch}/${path}`) };
  }

  const versioned = manifest.blobs?.[path];
  if (versioned) return { kind: "url", url: keyUrl(deps.bucketUrl, versioned) };

  if (path.startsWith("team/")) {
    const start = partStartFor(path, manifest);
    if (start === null) return { kind: "missing" };
    if (!part || part.start !== start) return { kind: "need_part", start };
    const key = part.blobs?.[path];
    return key ? { kind: "url", url: keyUrl(deps.bucketUrl, key) } : { kind: "missing" };
  }
  return { kind: "missing" };
}
