import { describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import type { ProductPage } from "../lib/catalog";
import { NO_THUMBNAIL } from "../lib/thumbnails";
import type IaFile from "../lib/types/IaFile";
import { ProductAside, ProductDocumentGroups } from "./ProductSections";

const file = (title: string, author: string, docType: string) =>
  ({ title, author, docType, url: `/files/${title}/`, thumbnail: NO_THUMBNAIL }) as IaFile;
const docTypes = { "parts-list": "Parts List", article: "Article" };
const product = (model: string, documents: string[] = []) =>
  ({
    title: `Nikon ${model}`,
    url: `/products/nikon/${model}/`,
    make: { id: "nikon", name: "Nikon" },
    type: { slug: "film-cameras", label: "Film cameras" },
    documents,
  }) as unknown as ProductPage;

const show = async (jsx: JSX.Element) => {
  document.body.innerHTML = await jsxToString(jsx);
};
const texts = (selector: string) =>
  [...document.querySelectorAll(selector)].map((e) => e.textContent!.replace(/\s+/g, " ").trim());

describe("ProductDocumentGroups", () => {
  it("heads each group with whose they are and how many, and each card with its kind and author", async () => {
    await show(
      <ProductDocumentGroups
        make="Nikon"
        documents={{ fromMake: [file("F3", "Nikon", "parts-list")], independent: [file("F3 SPT", "SPT Journal", "article")] }}
        related={[file("MD-4", "Nikon", "parts-list")]}
        docTypes={docTypes}
      />,
    );
    expect(texts("h2")).toEqual(["From Nikon 1", "Independent 1", "Related documents 1"]);
    expect(texts(".resourceInfo")).toEqual(["Parts List | Nikon", "Article | SPT Journal", "Parts List | Nikon"]);
  });

  it("leaves out a group with none", async () => {
    await show(
      <ProductDocumentGroups make="Nikon" documents={{ fromMake: [], independent: [file("A", "B", "article")] }} related={[]} docTypes={docTypes} />,
    );
    expect(texts("h2")).toEqual(["Independent 1"]);
  });
});

describe("ProductAside", () => {
  it("lists what it goes with and similar products, linking to all of them", async () => {
    await show(<ProductAside page={product("F3")} goesWith={[product("MD-4")]} similar={[product("F2", ["a", "b"])]} />);
    expect(texts("h2")).toEqual(["Goes with", "Similar Nikon film cameras"]);
    expect(texts("li a")).toEqual(["Nikon MD-4", "Nikon F2"]);
    expect(document.querySelector(".searchCount")!.getAttribute("title")).toBe("2 documents");
    expect(document.querySelector(".productAsideAll")!.getAttribute("href")).toBe("/film-cameras/nikon/");
  });

  it("isn't there when it has nothing to list", async () => {
    await show(<div><ProductAside page={product("F3")} goesWith={[]} similar={[]} /></div>);
    expect(document.querySelector("aside")).toBeNull();
  });
});
