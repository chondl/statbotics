// The lines module (unit W3's, interfaces 8) as W1's tests see it: every call recorded,
// nothing sent.
import { vi } from "vitest";

export const request = vi.fn();
export const publishProbe = vi.fn();
export const idleProbe = vi.fn();
export const error = vi.fn();
export const sentryTest = vi.fn();
export const flush = vi.fn();
export const copyLine = vi.fn();
export const clientLimits = vi.fn();
export const observeFailed = vi.fn();

export function clearLines(): void {
  for (const f of [request, publishProbe, idleProbe, error, sentryTest, flush, copyLine, clientLimits, observeFailed]) {
    f.mockClear();
  }
}

// Every argument of every recorded call, as JSON text.
export function everyLine(): string {
  return JSON.stringify(
    [request, publishProbe, idleProbe, error, sentryTest].flatMap((f) =>
      f.mock.calls.map((args) => args.map((a) => (a instanceof Error ? `${a.name}: ${a.message}` : a))),
    ),
  );
}
