import { describe, it, expect } from "vitest";
import { isBeta } from "./siteEnv";

describe("isBeta", () => {
  it("is the live site unless SITE_ENV says beta", () => {
    expect(isBeta({})).toBe(false);
    expect(isBeta({ SITE_ENV: "" })).toBe(false);
    expect(isBeta({ SITE_ENV: "beta" })).toBe(true);
  });

  it("refuses any other value", () => {
    expect(() => isBeta({ SITE_ENV: "Beta" })).toThrow('SITE_ENV is "Beta"');
  });
});
