// Team icons on the bubble charts (item 6): which teams are drawn as icons, in what
// order and at what size. Import-free, erasable TypeScript, tested by
// tests/bubbleIcons.test.mjs.

export type BubblePoint = { team: number; x: number; y: number; z?: number };

export type View = { xMin: number; xMax: number; yMin: number; yMax: number };

export const STANDOUT_LIMIT_COMPUTER = 150;
export const STANDOUT_LIMIT_PHONE = 40;
export const PHONE_MAX_WIDTH = 767;

export const ICON_SIZE_CONSTANT = { computer: 20, phone: 14 };
const ICON_SIZE_RANGE = { computer: [12, 32], phone: [8, 20] };
export const ICON_HOVER_SIZE = 40;

export function isPhoneWidth(windowWidth: number): boolean {
  return windowWidth > 0 && windowWidth <= PHONE_MAX_WIDTH;
}

export function standoutLimit(windowWidth: number): number {
  return isPhoneWidth(windowWidth) ? STANDOUT_LIMIT_PHONE : STANDOUT_LIMIT_COMPUTER;
}

function finite(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v);
}

// The points inside a zoomed view; every point when there is no view.
export function inView<P extends BubblePoint>(points: P[], view: View | null): P[] {
  if (!view) return points;
  return points.filter(
    (p) => p.x >= view.xMin && p.x <= view.xMax && p.y >= view.yMin && p.y <= view.yMax
  );
}

// The standout teams: the union of the top k on X and the top k on Y, with k raised
// until the union reaches the limit (or every team).
export function selectStandouts(points: BubblePoint[], limit: number): number[] {
  const usable = points.filter((p) => finite(p.x) && finite(p.y));
  const byX = [...usable].sort((a, b) => b.x - a.x || a.team - b.team);
  const byY = [...usable].sort((a, b) => b.y - a.y || a.team - b.team);
  const chosen: number[] = [];
  const seen: { [team: number]: true } = {};
  const add = (team: number) => {
    if (!seen[team]) {
      seen[team] = true;
      chosen.push(team);
    }
  };
  const max = Math.min(limit, usable.length);
  for (let i = 0; i < usable.length && chosen.length < max; i++) {
    add(byX[i].team);
    if (chosen.length >= max) break;
    add(byY[i].team);
  }
  return chosen;
}

// Drawing order: weakest first, so the strongest (largest X + Y) sit on top.
export function drawOrder<P extends BubblePoint>(points: P[]): P[] {
  return [...points].sort((a, b) => a.x + a.y - (b.x + b.y) || a.team - b.team);
}

// Icon size in pixels per team: constant without a Z column; with one, the icon's
// area follows Z between the smallest and largest size.
export function iconSizes(
  points: BubblePoint[],
  opts: { phone: boolean; constantZ: boolean }
): Map<number, number> {
  const sizes = new Map<number, number>();
  const kind = opts.phone ? "phone" : "computer";
  if (opts.constantZ) {
    points.forEach((p) => sizes.set(p.team, ICON_SIZE_CONSTANT[kind]));
    return sizes;
  }
  const [lo, hi] = ICON_SIZE_RANGE[kind];
  const zs = points.map((p) => p.z).filter(finite);
  const zMin = zs.length ? Math.min(...zs) : 0;
  const zMax = zs.length ? Math.max(...zs) : 0;
  points.forEach((p) => {
    const t = finite(p.z) && zMax > zMin ? (p.z - zMin) / (zMax - zMin) : 0.5;
    const area = lo * lo + t * (hi * hi - lo * lo);
    sizes.set(p.team, Math.round(Math.sqrt(area)));
  });
  return sizes;
}

// The transform of an icon under the pointer: enlarged around its point, keeping the
// transform it already has. The chart centers an image on its point with a shift of half
// its size; dropping that shift would move the icon's corner to the point.
export function hoverTransform(original: string, cx: number, cy: number, k: number): string {
  return `translate(${cx},${cy}) scale(${k}) translate(${-cx},${-cy}) ${original}`.trim();
}
