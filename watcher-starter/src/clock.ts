// The starter's two clocks (the rehearsal design, "Which readings follow it").
//
// The wall clock times intervals: the asking tiers' periods, the write right's expiry, the
// alarm. The calendar clock gives the date the starter believes it is: the rehearsal clock
// when the setting CLOCK_PLAN holds a plan, the wall clock when it is unset or empty
// (production). The plan is the backend's (`backend/src/clock.py`): the same JSON, the same
// reading.

// The wall clock in ms since the epoch; the suite replaces `now` with a clock it moves.
export const wall = { now: (): number => Date.now() };

export type Segment = { fromMs: number; toMs: number; rate: number };
export type Plan = { startWallMs: number; segments: Segment[] };

const MIN_RATE = 1;
const MAX_RATE = 6;
const UTC_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/;

function utcMs(value: unknown, where: string): number {
  if (typeof value !== "string" || !UTC_TIME.test(value)) {
    throw new Error(`CLOCK_PLAN: ${where} is not a UTC time ending in Z: ${JSON.stringify(value)}`);
  }
  const ms = Date.parse(value);
  if (Number.isNaN(ms)) throw new Error(`CLOCK_PLAN: ${where} is not a time: ${JSON.stringify(value)}`);
  return ms;
}

// The plan in `text`, refused naming what is wrong, as `parse_plan` refuses it.
export function parsePlan(text: string): Plan {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    throw new Error("CLOCK_PLAN: not JSON");
  }
  if (typeof data !== "object" || data === null || Array.isArray(data)) throw new Error("CLOCK_PLAN: not an object");
  const keys = Object.keys(data).sort().join(",");
  if (keys !== "segments,start_wall") throw new Error(`CLOCK_PLAN: keys must be start_wall and segments, not ${keys}`);
  const raw = data as { start_wall: unknown; segments: unknown };
  const startWallMs = utcMs(raw.start_wall, "start_wall");
  if (!Array.isArray(raw.segments) || raw.segments.length === 0) throw new Error("CLOCK_PLAN: no segment");
  const segments: Segment[] = raw.segments.map((s: unknown, i: number) => {
    if (typeof s !== "object" || s === null || Object.keys(s).sort().join(",") !== "from,rate,to") {
      throw new Error(`CLOCK_PLAN: segment ${i} must have from, to and rate`);
    }
    const seg = s as { from: unknown; to: unknown; rate: unknown };
    const fromMs = utcMs(seg.from, `segment ${i} from`);
    const toMs = utcMs(seg.to, `segment ${i} to`);
    if (toMs <= fromMs) throw new Error(`CLOCK_PLAN: segment ${i} is empty or runs backwards`);
    if (typeof seg.rate !== "number" || !Number.isInteger(seg.rate) || seg.rate < MIN_RATE || seg.rate > MAX_RATE) {
      throw new Error(`CLOCK_PLAN: segment ${i}'s rate is not an integer from ${MIN_RATE} to ${MAX_RATE}`);
    }
    return { fromMs, toMs, rate: seg.rate };
  });
  for (let i = 1; i < segments.length; i++) {
    if (segments[i].fromMs !== segments[i - 1].toMs) throw new Error(`CLOCK_PLAN: segment ${i} does not start where ${i - 1} ends`);
  }
  return { startWallMs, segments };
}

// The rehearsal clock's time at the wall time `wallMs` (`rehearsal_time`).
export function rehearsalTime(plan: Plan, wallMs: number): number {
  if (wallMs <= plan.startWallMs) return plan.segments[0].fromMs;
  let left = wallMs - plan.startWallMs;
  for (const seg of plan.segments) {
    const length = (seg.toMs - seg.fromMs) / seg.rate;
    if (left < length) return seg.fromMs + left * seg.rate;
    left -= length;
  }
  return plan.segments[plan.segments.length - 1].toMs;
}

// The calendar clock's reading at the wall time `wallMs`.
export function calendarTime(plan: Plan | null, wallMs: number): number {
  return plan === null ? wallMs : rehearsalTime(plan, wallMs);
}
