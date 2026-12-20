// The latency histogram both the API latency lines (lines/) and the client-limits lines
// (limits/) count in: the server's slow threshold, bounds and bucket names
// (backend/src/failures/api_lines.py: API_SLOW_S, BOUNDS, BUCKETS), so the readers sum
// every part's buckets alike.
export const API_SLOW_S = 1;
export const BOUNDS = [0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 300.0];
export const BUCKETS = ["b_0_05", "b_0_1", "b_0_25", "b_0_5", "b_1", "b_2", "b_5", "b_10", "b_30", "b_60", "b_300", "b_inf"];

export function bucketOf(bounds: number[], value: number): number {
  // As Python's bisect_left: the first bound at or above the value.
  let i = 0;
  while (i < bounds.length && bounds[i] < value) i += 1;
  return i;
}

// As api_lines.percentile: the bucket where the rank falls, interpolated inside it (the
// last bucket ends at the maximum), never above the maximum; 0 for no request.
export function percentile(counts: number[], bounds: number[], p: number, max: number): number {
  const total = counts.reduce((a, b) => a + b, 0);
  if (total === 0) return 0;
  const rank = p * total;
  let seen = 0;
  for (let i = 0; i < counts.length; i++) {
    const c = counts[i];
    if (c && seen + c >= rank) {
      const lo = i === 0 ? 0 : bounds[i - 1];
      let hi = i < bounds.length ? bounds[i] : max;
      if (lo <= max && max < hi) hi = max;
      return round3(Math.min(lo + ((hi - lo) * (rank - seen)) / c, max));
    }
    seen += c;
  }
  return round3(max);
}

/** The time a request waited on the row store: for the publish number, and for its answer. */
export function storeWaitMs(e: { inForceMs: number | null; storeMs: number | null }): number {
  return (e.inForceMs === null ? 0 : e.inForceMs) + (e.storeMs === null ? 0 : e.storeMs);
}

export function round3(x: number): number {
  return Math.round(x * 1000) / 1000;
}
