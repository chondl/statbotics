// The starter's calendar: watch days by the backend's window, live seasons, the tiers' edges
// and the nightly pass's start at 03:00 Pacific, once a night.
import { env } from "cloudflare:test";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { inWindow, liveSeasons, nightlyDue, pacific, settled, tierOf, watchDay } from "../src/calendar";
import { calendarTime, parsePlan } from "../src/clock";
import { settingsOf } from "../src/settings";
import { at, cycle, event, FakePurge, FakeTba, fakeOutside, fresh, grant, Machines } from "./fakes";

const s = settingsOf(env);
const ms = (iso: string) => Date.parse(iso);

describe("watch days", () => {
  // events_in_play: start <= UTC date of now + 14 h, end >= UTC date of now - 12 h.
  const e = event("2026casj", "2026-03-20", "2026-03-22");

  it("opens 14 hours before the start date's 00:00 UTC and closes 12 hours after the end date's end", () => {
    expect(inWindow(e, ms("2026-03-19T09:59:59Z"))).toBe(false);
    expect(inWindow(e, ms("2026-03-19T10:00:00Z"))).toBe(true);
    expect(inWindow(e, ms("2026-03-23T11:59:59Z"))).toBe(true);
    expect(inWindow(e, ms("2026-03-23T12:00:00Z"))).toBe(false);
  });

  it("is a watch day while any event is in its window, except in a stretch marked without play", () => {
    const other = event("2026txhou", "2026-04-01", "2026-04-03");
    expect(watchDay([e, other], ms("2026-03-21T18:00:00Z"), s)).toBe(true);
    expect(watchDay([e, other], ms("2026-03-27T18:00:00Z"), s)).toBe(false);
    const marked = { ...s, withoutPlay: [[ms("2026-03-21T17:00:00Z"), ms("2026-03-21T19:00:00Z")]] as [number, number][] };
    expect(watchDay([e], ms("2026-03-21T18:00:00Z"), marked)).toBe(false);
    expect(watchDay([e], ms("2026-03-21T19:00:00Z"), marked)).toBe(true);
  });

  it("follows the rehearsal clock when a clock plan is set", () => {
    const plan = parsePlan(
      JSON.stringify({ start_wall: "2027-01-05T16:00:00Z", segments: [{ from: "2026-03-21T13:30:00Z", to: "2026-03-21T16:00:00Z", rate: 3 }] }),
    );
    expect(calendarTime(plan, ms("2027-01-05T15:00:00Z"))).toBe(ms("2026-03-21T13:30:00Z"));
    expect(calendarTime(plan, ms("2027-01-05T16:10:00Z"))).toBe(ms("2026-03-21T14:00:00Z"));
    expect(calendarTime(plan, ms("2027-01-06T00:00:00Z"))).toBe(ms("2026-03-21T16:00:00Z"));
    expect(calendarTime(null, 1234)).toBe(1234);
  });
});

describe("live seasons", () => {
  it("holds the previous season until Dec 28 00:00 Pacific of its year", () => {
    expect(liveSeasons(2027, ms("2026-12-28T07:59:59Z"))).toEqual([2027, 2026]);
    expect(liveSeasons(2027, ms("2026-12-28T08:00:00Z"))).toEqual([2027]);
  });
});

describe("tiers", () => {
  const now = ms("2026-03-01T12:00:00Z");

  it("puts each event in its tier by its start date, its window and its settling", () => {
    expect(tierOf(event("a", "2026-03-01", "2026-03-03"), now, s)).toBe("near"); // playing
    expect(tierOf(event("b", "2026-03-08", "2026-03-10"), now, s)).toBe("near"); // 6.5 days out
    expect(tierOf(event("c", "2026-03-09", "2026-03-11"), now, s)).toBe("mid"); // 7.5 days out
    expect(tierOf(event("d", "2026-04-29", "2026-05-01"), now, s)).toBe("mid"); // 58.5 days out
    expect(tierOf(event("e", "2026-05-01", "2026-05-03"), now, s)).toBe("far"); // 60.5 days out
    expect(tierOf(event("f", "2026-02-25", "2026-02-27"), now, s)).toBe("ended"); // 84 h not passed
    expect(tierOf(event("g", "2026-02-20", "2026-02-22"), now, s)).toBe("settled");
    expect(tierOf(event("h", "", "2026-02-22"), now, s)).toBe("near"); // undated: every cycle
  });

  it("settles 84 hours after the end date's 00:00 UTC", () => {
    const e = event("x", "2026-02-25", "2026-02-27");
    expect(settled(e, ms("2026-03-02T11:59:59Z"))).toBe(false);
    expect(settled(e, ms("2026-03-02T12:00:00Z"))).toBe(true);
  });
});

describe("the nightly pass's hour", () => {
  it("is due from 03:00 Pacific, once a date, in standard and daylight time", () => {
    expect(pacific(ms("2026-01-15T10:59:00Z"))).toEqual({ date: "2026-01-15", hour: 2 });
    expect(nightlyDue(ms("2026-01-15T10:59:00Z"), "2026-01-14")).toBeNull();
    expect(nightlyDue(ms("2026-01-15T11:00:00Z"), "2026-01-14")).toBe("2026-01-15");
    expect(nightlyDue(ms("2026-01-15T11:00:00Z"), "2026-01-15")).toBeNull();
    expect(nightlyDue(ms("2026-07-15T10:00:00Z"), "2026-07-14")).toBe("2026-07-15");
  });
});

describe("the calendar in the private bucket", () => {
  const tba = new FakeTba();
  const machines = new Machines();
  beforeEach(async () => {
    await fresh();
    fakeOutside(tba, new FakePurge());
    machines.install();
  });
  afterEach(() => vi.restoreAllMocks());

  it("is written at each alarm with the watch day, the live seasons and the watcher", async () => {
    tba.set("events/2026", [event("2026casj", "2026-03-20", "2026-03-22"), event("2026nodate", "", "")]);
    at("2026-03-21T18:00:00Z");
    await cycle();
    const obj = await env.PRIVATE.get("watcher/calendar.json");
    const cal = (await obj!.json()) as Record<string, unknown>;
    expect(cal.watch_day).toBe(true);
    expect(cal.live_seasons).toEqual([2026]);
    expect(cal.undated).toEqual(["2026nodate"]);
    expect((cal.watcher as { instance: string }).instance).toMatch(/^watcher-aaaaaaaaaaaa-1$/);
    expect(cal.written_ms).toBe(ms("2026-03-21T18:00:00Z"));
    const state = await grant().state();
    expect(state.watcher?.name).toBe("watcher-aaaaaaaaaaaa-1");
  });
});
