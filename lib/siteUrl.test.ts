import { describe, it, expect } from "vitest";
import { SITE_URL, canonicalUrl } from "./siteUrl";

describe("canonicalUrl", () => {
  it("is the page's path on the site's own address", () => {
    expect(SITE_URL).toBe("https://repaircameras.org");
    expect(canonicalUrl("/products/werra/werra/")).toBe("https://repaircameras.org/products/werra/werra/");
    expect(canonicalUrl("/")).toBe("https://repaircameras.org/");
  });
});
