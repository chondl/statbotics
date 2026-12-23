// The starter's settings have no defaults: one left out or malformed is refused by name.
import { env } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { settingsOf } from "../src/settings";

describe("settings", () => {
  it("refuses a setting left out, naming it", () => {
    for (const name of ["CURRENT_SEASON", "TBA_URL", "TBA_AUTH_KEY", "PURGE_TOKEN", "WATCHER_CYCLE_S", "WATCHER_INSTANCE_TYPE"]) {
      expect(() => settingsOf({ ...env, [name]: undefined }), name).toThrow(name);
    }
  });

  it("refuses malformed values", () => {
    expect(() => settingsOf({ ...env, WATCHER_CYCLE_S: "0" })).toThrow("WATCHER_CYCLE_S");
    expect(() => settingsOf({ ...env, WATCHER_INSTANCE_TYPE: '{"vcpu": 1}' })).toThrow("WATCHER_INSTANCE_TYPE");
    expect(() => settingsOf({ ...env, TBA_URL: "https://tba.test/" })).toThrow("TBA_URL");
    expect(() => settingsOf({ ...env, WITHOUT_PLAY: '[["2026-03-21T17:00:00Z"]]' })).toThrow("WITHOUT_PLAY");
    expect(() => settingsOf({ ...env, CLOCK_PLAN: "{}" })).toThrow("CLOCK_PLAN");
    expect(() => settingsOf({ ...env, WATCHER_SETTING_NAMES: "CURRENT_SEASON,ROW_STORE_TOKEN" })).toThrow("ROW_STORE_TOKEN");
    expect(() => settingsOf({ ...env, WATCHER_SETTING_NAMES: "CURRENT_SEASON,PURGE_TOKEN" })).toThrow("PURGE_TOKEN");
  });

  it("holds the rehearsal's stretches without play and token on a rehearsal starter only", () => {
    const production = {
      ...env,
      TBA_URL: "https://www.thebluealliance.com/api/v3/",
      DATA_ADDRESS: "data-statbotics.popcornpenguins.com",
      WITHOUT_PLAY: undefined,
      STARTER_REHEARSAL_TOKEN: undefined,
    };
    const p = settingsOf(production);
    expect(p.rehearsalToken).toBeNull();
    expect(p.withoutPlay).toEqual([]);
    expect(() => settingsOf({ ...production, WITHOUT_PLAY: "[]" })).toThrow("WITHOUT_PLAY");
    expect(() => settingsOf({ ...production, STARTER_REHEARSAL_TOKEN: "t" })).toThrow("STARTER_REHEARSAL_TOKEN");
    // A rehearsal starter must hold both.
    expect(() => settingsOf({ ...env, STARTER_REHEARSAL_TOKEN: undefined })).toThrow("STARTER_REHEARSAL_TOKEN");
    expect(() => settingsOf({ ...env, WITHOUT_PLAY: undefined })).toThrow("WITHOUT_PLAY");
    expect(settingsOf({ ...env, WITHOUT_PLAY: '[["2026-03-21T17:00:00Z", "2026-03-21T19:00:00Z"]]' }).withoutPlay).toEqual([
      [Date.parse("2026-03-21T17:00:00Z"), Date.parse("2026-03-21T19:00:00Z")],
    ]);
  });

  it("passes the named settings, and only those, to each container", () => {
    expect(settingsOf(env).containerEnv).toEqual({
      CURRENT_SEASON: "2026",
      TBA_URL: "https://tba.test/api/v3/",
      TBA_AUTH_KEY: "tba-key-for-tests",
    });
    expect(settingsOf({ ...env, WATCHER_INSTANCE_TYPE: "standard-1" }).watcherInstanceType).toBe("standard-1");
  });

  it("refuses a named setting that the grant sets itself at each start", () => {
    for (const name of ["WATCHER_GRANT", "WATCHER_INSTANCE", "WATCHER_DATA_URL"]) {
      expect(() => settingsOf({ ...env, [name]: "x", WATCHER_SETTING_NAMES: `CURRENT_SEASON,${name}` }), name).toThrow(name);
    }
  });
});
