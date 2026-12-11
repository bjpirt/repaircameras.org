import { describe, it, expect } from "vitest";
import { buildCatalog } from "./catalog";
import { checkCatalog } from "./catalogChecks";
import type { Document } from "./documents";

const types = [{ slug: "film-cameras", label: "Film cameras" }];
const records = {
  makes: { nikon: { id: "nikon", name: "Nikon", aliases: [], body: "" } },
  products: {
    "nikon/f2": { id: "nikon/f2", make: "nikon", model: "F2", productType: "film-cameras", aliases: [],
      relatedLinks: ["f2-video", "gone"], troubleshooting: [], body: "" },
  },
};
const doc = (id: string, products: string[], publication?: string, related: string[] = []): Document => ({
  id, products, related, docType: "guide",
  entry: { identifier: `repaircameras-${id}`, file: `${id}.pdf`, title: id, ...(publication && { publication }) },
});
const documents = [doc("f2-manual", ["nikon/f2"]), doc("orphan", []), doc("issue", [], "spt-journal"),
  doc("md-12-manual", [], undefined, ["nikon/f2"])];
const catalog = buildCatalog(records, types, documents);

describe("checkCatalog", () => {
  const redirects = [
    { from: "/cameras/nikon/f2/", to: "/products/nikon/f2/" },
    { from: "/cameras/nikon/", to: "/products/nikon/" },
    { from: "/old-file/", to: "/files/f2-manual/" },
    { from: "/cameras/nikon/f3/", to: "/products/nikon/f3/" },
    { from: "/old-about/", to: "/about/" },
  ];
  const { broken, unused } = checkCatalog(catalog, documents, ["f2-video", "spare"], redirects, ["/about/"]);

  it("reports a missing link and a redirect to a page that isn't built", () => {
    expect(broken).toEqual([
      "data/products/nikon/f2.md lists link gone, which isn't in site/_data/links/",
      "redirect /cameras/nikon/f3/ goes to /products/nikon/f3/, which the site doesn't build",
    ]);
  });

  it("counts the Library as a page, and its documents as listed", () => {
    const withLibrary = checkCatalog(catalog, documents, ["f2-video", "spare"],
      [{ from: "/general/", to: "/library/" }], [], { url: "/library/", documents: ["orphan"] });
    expect(withLibrary.broken).toEqual(["data/products/nikon/f2.md lists link gone, which isn't in site/_data/links/"]);
    expect(withLibrary.unused).toEqual(["link spare isn't listed by any product"]);
  });

  it("warns about a document no product lists (issues aside) and an unused link", () => {
    expect(unused).toEqual([
      "repaircameras-orphan is published but lists no product",
      "link spare isn't listed by any product",
    ]);
  });
});
