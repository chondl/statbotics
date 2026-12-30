// Where the bubble charts write a team's number: above its dot, or, when a label written
// earlier is in the way there, below, right or left of it. Import-free, erasable
// TypeScript, tested by tests/bubbleLabels.test.mjs.

export type Box = { x: number; y: number; width: number; height: number };

export type Dot = { x: number; y: number; r: number };

// A label in drawing order: its dot, and the box the chart gave it above the dot. The box
// holds `pad` pixels around the text on every side.
export type LabelBox = { dot: Dot; above: Box; pad: number };

// Pixels between the dot's edge and the text of a label below, right or left of it.
const GAP = 4;
// Pixels kept clear around the text of a label that was moved.
const CLEAR_X = 3;
const CLEAR_Y = 1;

const intersects = (a: Box, b: Box) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;

const textOf = (box: Box, pad: number): Box => ({
  x: box.x + pad,
  y: box.y + pad,
  width: box.width - 2 * pad,
  height: box.height - 2 * pad,
});

const inside = (a: Box, plot: Box) =>
  a.x >= plot.x &&
  a.y >= plot.y &&
  a.x + a.width <= plot.x + plot.width &&
  a.y + a.height <= plot.y + plot.height;

const distance = (ax: number, ay: number, bx: number, by: number) => Math.hypot(ax - bx, ay - by);

function otherPlaces({ dot, above: { width, height }, pad }: LabelBox): Box[] {
  const away = dot.r + GAP - pad;
  return [
    { x: dot.x - width / 2, y: dot.y + away, width, height },
    { x: dot.x + away, y: dot.y - height / 2, width, height },
    { x: dot.x - away - width, y: dot.y - height / 2, width, height },
  ];
}

// The text covers no other team's dot, and does not read as another team's number: no other
// dot is nearer to it, save one that overlaps the team's own.
function readsAsOwn(box: Box, { dot, pad }: LabelBox, dots: Dot[]): boolean {
  const text = textOf(box, pad);
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  const own = distance(cx, cy, dot.x, dot.y);
  return dots.every((d) => {
    if (d === dot) return true;
    if (intersects(text, { x: d.x - d.r, y: d.y - d.r, width: 2 * d.r, height: 2 * d.r })) return false;
    return distance(d.x, d.y, dot.x, dot.y) < d.r + dot.r || distance(cx, cy, d.x, d.y) > own;
  });
}

// The box of each label, or null for one with no free place. Labels above their dots are
// settled first, the earlier of two that overlap staying, so no label loses its place above
// to one that was moved.
export function placeLabels(labels: LabelBox[], dots: Dot[], plot: Box): (Box | null)[] {
  const boxes: Box[] = [];
  const texts: Box[] = [];
  const take = (box: Box, pad: number) => {
    boxes.push(box);
    texts.push(textOf(box, pad));
    return box;
  };
  const clear = (box: Box, pad: number) => {
    const t = textOf(box, pad);
    const wide = {
      x: t.x - CLEAR_X,
      y: t.y - CLEAR_Y,
      width: t.width + 2 * CLEAR_X,
      height: t.height + 2 * CLEAR_Y,
    };
    return !texts.some((other) => intersects(other, wide));
  };
  const above = labels.map((l) =>
    boxes.some((b) => intersects(b, l.above)) ? null : take(l.above, l.pad)
  );
  return above.map((box, i) => {
    if (box) return box;
    const l = labels[i];
    const moved = otherPlaces(l).find(
      (b) => inside(textOf(b, l.pad), plot) && clear(b, l.pad) && readsAsOwn(b, l, dots)
    );
    return moved ? take(moved, l.pad) : null;
  });
}
