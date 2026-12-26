// The starter's settings have no defaults: one left out or malformed is refused by name.
import { env } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import productionContract from "../../backend/tests/data/watcher_production_contract.json";
import { settingsOf } from "../src/settings";
import { PRODUCTION } from "./fakes";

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
      WATCHER_SETTING_NAMES: "TBA_AUTH_KEY",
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

  it("accepts the rehearsal's instance types and refuses one beyond Cloudflare's custom limits", () => {
    // The rig's values (backend/matchday/matchday.env, as matchday_watcher.starter_instance
    // writes them): the watcher on 2 vCPU for its upload process, both with 6 GiB.
    const s = settingsOf(env);
    expect(s.watcherInstanceType).toEqual({ vcpu: 2, memoryMib: 6144, diskMb: 8000 });
    expect(s.nightlyInstanceType).toEqual({ vcpu: 1, memoryMib: 6144, diskMb: 8000 });
    expect(settingsOf({ ...env, WATCHER_INSTANCE_TYPE: '{"vcpu":4,"memoryMib":12288,"diskMb":20000}' }).watcherInstanceType)
      .toEqual({ vcpu: 4, memoryMib: 12288, diskMb: 20000 });
    for (const [key, value] of [["vcpu", 5], ["memoryMib", 12289], ["diskMb", 20001]] as const) {
      const type = JSON.stringify({ vcpu: 2, memoryMib: 6144, diskMb: 8000, [key]: value });
      expect(() => settingsOf({ ...env, WATCHER_INSTANCE_TYPE: type }), key).toThrow(`WATCHER_INSTANCE_TYPE asks ${key}`);
    }
  });

  it("passes SEASON_WIDE_FIELDS to the container, left_out on a rehearsal starter only", () => {
    // The rig's rehearsal starter (matchday.env's MATCHDAY_SEASON_WIDE_FIELDS): named, so each
    // container leaves the season-wide fields out as the reference publish does.
    const names = `${env.WATCHER_SETTING_NAMES},SEASON_WIDE_FIELDS`;
    const rehearsal = settingsOf({ ...env, SEASON_WIDE_FIELDS: "left_out", WATCHER_SETTING_NAMES: names });
    expect(rehearsal.containerEnv.SEASON_WIDE_FIELDS).toBe("left_out");
    expect(rehearsal.seasonWideFields).toBe("left_out");
    // Unset, the watcher writes as production does.
    expect(settingsOf(env).seasonWideFields).toBe("embedded");
    expect(settingsOf(env).containerEnv).not.toHaveProperty("SEASON_WIDE_FIELDS");
    // Given but not named, no container would hold it: refused.
    expect(() => settingsOf({ ...env, SEASON_WIDE_FIELDS: "left_out" })).toThrow("SEASON_WIDE_FIELDS");
    expect(() => settingsOf({ ...env, SEASON_WIDE_FIELDS: "partly", WATCHER_SETTING_NAMES: names })).toThrow(
      "SEASON_WIDE_FIELDS",
    );
    // A production starter may not leave the fields out (backend/src/settings.py's rule for a
    // process given no rehearsal setting); `embedded` is production's value.
    const production = {
      ...env,
      TBA_URL: "https://www.thebluealliance.com/api/v3/",
      DATA_ADDRESS: "data-statbotics.popcornpenguins.com",
      WITHOUT_PLAY: undefined,
      STARTER_REHEARSAL_TOKEN: undefined,
      WATCHER_SETTING_NAMES: "TBA_AUTH_KEY,SEASON_WIDE_FIELDS",
    };
    expect(() => settingsOf({ ...production, SEASON_WIDE_FIELDS: "left_out" })).toThrow("SEASON_WIDE_FIELDS");
    expect(settingsOf({ ...production, SEASON_WIDE_FIELDS: "embedded" }).seasonWideFields).toBe("embedded");
  });

  it("takes a production starter's settings as the production deploy gives them: 2 processors and 6 GiB, production's data address", () => {
    const p = settingsOf({ ...env, ...PRODUCTION });
    expect(p.watcherInstanceType).toEqual({ vcpu: 2, memoryMib: 6144, diskMb: 8000 });
    expect(p.nightlyInstanceType).toEqual({ vcpu: 2, memoryMib: 6144, diskMb: 8000 });
    expect(p.dataAddress).toBe(productionContract.starter_settings.vars.DATA_ADDRESS);
    expect(p.currentSeason).toBe(2027);
    expect(p.rehearsalToken).toBeNull();
    expect(p.containerEnv).toEqual({ TBA_AUTH_KEY: "tba-key-for-tests" });
  });

  it("refuses, on a production starter, to pass a container any setting that would make it a rehearsal process or that the grant sets", () => {
    // backend/src/settings.py: a process given CURRENT_SEASON, TBA_URL or CLOCK_PLAN is a
    // rehearsal process, whose guards refuse production's buckets.
    const values = { CLOCK_PLAN: "", WATCHER_GRANT: "x", WATCHER_INSTANCE: "x", WATCHER_DATA_URL: "x" };
    for (const name of productionContract.starter_settings.never_passed) {
      if (name === "WITHOUT_PLAY" || name === "STARTER_REHEARSAL_TOKEN") continue; // a production starter holds neither
      const given = { ...env, ...PRODUCTION, ...values, WATCHER_SETTING_NAMES: `TBA_AUTH_KEY,${name}` };
      expect(() => settingsOf(given), name).toThrow(name);
    }
  });

  it("refuses a named setting that the grant sets itself at each start", () => {
    for (const name of ["WATCHER_GRANT", "WATCHER_INSTANCE", "WATCHER_DATA_URL"]) {
      expect(() => settingsOf({ ...env, [name]: "x", WATCHER_SETTING_NAMES: `CURRENT_SEASON,${name}` }), name).toThrow(name);
    }
  });
});
