import { describe, it, expect } from "vitest";
import { redirectList, redirectPage } from "./redirects";

describe("redirectList", () => {
  it("lists the redirects in order of their old URL", () => {
    expect(redirectList([{ from: "/b/", to: "/c/" }, { from: "/a/", to: "/d/" }])).toEqual([
      { from: "/a/", to: "/d/" },
      { from: "/b/", to: "/c/" },
    ]);
  });

  it("takes a PDF the site used to host, as a folder", () => {
    const pdf = { from: "/files/canon/canon-t70.pdf/", to: "/files/canon-t70/" };
    expect(redirectList([pdf])).toEqual([pdf]);
  });

  it("refuses anything that isn't a site path", () => {
    expect(() => redirectList([{ from: "/a/", to: "https://example.com/" }])).toThrow(
      "Redirect /a/ → https://example.com/: https://example.com/ must be a site path like /cameras/nikon/f2/",
    );
    expect(() => redirectList([{ from: "/a", to: "/b/" }])).toThrow("/a must be a site path");
  });
});

describe("redirectPage", () => {
  it("refreshes to the new address and names it canonical", () => {
    const html = redirectPage("/cameras/ilex/universal-leaf-shutter/", "https://repaircameras.org");
    expect(html).toContain('<meta http-equiv="refresh" content="0; url=/cameras/ilex/universal-leaf-shutter/" />');
    expect(html).toContain(
      '<link rel="canonical" href="https://repaircameras.org/cameras/ilex/universal-leaf-shutter/" />',
    );
    expect(html).toContain('<a href="/cameras/ilex/universal-leaf-shutter/">');
  });

  it("escapes the address", () => {
    expect(redirectPage('/a"b/', "")).toContain('url=/a&quot;b/"');
  });
});
