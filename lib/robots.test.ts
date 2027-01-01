import { describe, it, expect } from "vitest";
import { robotsTxt } from "./robots";

describe("robotsTxt", () => {
  it("opens the site to crawlers and names its sitemap", () => {
    expect(robotsTxt()).toBe("User-agent: *\nAllow: /\n\nSitemap: https://repaircameras.org/sitemap.xml");
  });
});
