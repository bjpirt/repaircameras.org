import { describe, it, expect } from "vitest";
import { robotsTxt } from "./robots";

describe("robotsTxt", () => {
  it("opens the live site to crawlers and names its sitemap", () => {
    expect(robotsTxt(false)).toBe("User-agent: *\nAllow: /\n\nSitemap: https://repaircameras.org/sitemap.xml");
  });

  it("blocks everything on the beta", () => {
    expect(robotsTxt(true)).toBe("User-agent: *\nDisallow: /");
  });
});
