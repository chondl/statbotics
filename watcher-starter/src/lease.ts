// The write right (details, "The write right"). Pure: the grant keeps the state and its
// clock.
//
// One watcher instance holds the right at a time, with a number that only grows. The grant
// gives it only to the instance it has chosen to write (`designated`), and only while no
// other instance holds it: the holder keeps it until its time runs out (WATCHER_LEASE_S
// after its last renewal) or its container ends (the grant then clears it). A renewal by
// anyone but the holder, for another number than the one held, or after the time ran out, is
// refused: that holder writes nothing more and must ask again, for a higher number. The right
// has no release call: it ends with the holder's container (`ended`) or with its time.

export type Right = { holder: number; instance: string; until_ms: number };
export type LeaseState = { right: Right | null; highest: number; designated: string | null };

export type LeaseAnswer =
  | { status: 200; body: { holder: number; until_ms: number } }
  | { status: 409; body: { detail: string; holder: number | null } };

function held(state: LeaseState, nowMs: number): Right | null {
  return state.right !== null && state.right.until_ms > nowMs ? state.right : null;
}

export function lease(state: LeaseState, instance: string, nowMs: number, leaseMs: number): LeaseAnswer {
  const right = held(state, nowMs);
  if (instance !== state.designated) {
    return {
      status: 409,
      body: { detail: `instance ${instance} is not the one the grant has chosen to write`, holder: right?.holder ?? null },
    };
  }
  if (right !== null && right.instance !== instance) {
    return {
      status: 409,
      body: { detail: `holder ${right.holder} (instance ${right.instance}) holds the write right`, holder: right.holder },
    };
  }
  // A new right's number is the wall clock in ms, or one more than the last number given if
  // that is higher: so a grant made again (its storage removed, as the rehearsal's removal
  // does) gives numbers above every one an earlier grant gave, which the row store keeps the
  // highest of and refuses anything below.
  const holder = right !== null ? right.holder : Math.max(state.highest + 1, nowMs);
  state.highest = holder;
  state.right = { holder, instance, until_ms: nowMs + leaseMs };
  return { status: 200, body: { holder, until_ms: state.right.until_ms } };
}

// A renewal names the holder number it renews: a right given again since (a higher number)
// is not renewed by a request made for the older one.
export function renew(state: LeaseState, instance: string, holder: number, nowMs: number, leaseMs: number): LeaseAnswer {
  const right = held(state, nowMs);
  if (right === null || right.instance !== instance || right.holder !== holder) {
    return {
      status: 409,
      body: {
        detail:
          right === null
            ? `instance ${instance} holds no write right`
            : right.instance !== instance
              ? `holder ${right.holder} (instance ${right.instance}) holds the write right`
              : `the write right's holder is ${right.holder}, not ${holder}`,
        holder: right?.holder ?? null,
      },
    };
  }
  right.until_ms = nowMs + leaseMs;
  return { status: 200, body: { holder: right.holder, until_ms: right.until_ms } };
}

// The instance ended: the right it held is free at once.
export function ended(state: LeaseState, instance: string): void {
  if (state.right?.instance === instance) state.right = null;
}
