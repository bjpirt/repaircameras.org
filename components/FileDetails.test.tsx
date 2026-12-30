import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { beforeEach, describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import type { ProductPage } from "../lib/catalog";
import { NO_THUMBNAIL, PLACEHOLDER_THUMBNAIL_URL } from "../lib/thumbnails";
import type IaFile from "../lib/types/IaFile";
import { FileButtons, FileCover, FileDetails, MoreForProduct } from "./FileDetails";

const file = {
  id: "f3",
  title: "Nikon F3 Service Manual",
  author: "Nikon",
  pages: 190,
  size: 3040870,
  url: "/files/f3/",
  detailsUrl: "https://archive.org/details/f3",
  downloadUrl: "https://archive.org/download/f3/f3.pdf",
  embedUrl: "https://archive.org/embed/f3",
  thumbnail: NO_THUMBNAIL,
  cover: "/img/covers/f3.jpg",
  docType: "service-manual",
} as unknown as IaFile;
const f3 = { title: "Nikon F3", url: "/products/nikon/f3/", documents: ["f3", "parts"] } as unknown as ProductPage;

const show = async (jsx: JSX.Element) => {
  document.body.innerHTML = await jsxToString(jsx);
};
const rows = () => [...document.querySelectorAll("tr")].map((r) => [...r.children].map((c) => c.textContent!.trim()));

describe("FileDetails", () => {
  it("lists what's known, linking to the products", async () => {
    await show(<FileDetails file={file} kind="Service Manual" covers={[f3]} related={[]} />);
    expect(rows()).toEqual([
      ["Document type", "Service Manual"],
      ["Author", "Nikon"],
      ["Pages", "190"],
      ["File size", "2.9 MB PDF"],
      ["Covers", "Nikon F3"],
      ["Hosted by", "Internet Archive"],
    ]);
    expect(document.querySelector("li a")!.getAttribute("href")).toBe("/products/nikon/f3/");
  });

  it("leaves out what isn't", async () => {
    await show(<FileDetails file={{ ...file, author: undefined, pages: undefined, size: undefined }} covers={[]} related={[f3]} />);
    expect(rows().map(([label]) => label)).toEqual(["Also useful for", "Hosted by"]);
  });
});

describe("FileCover", () => {
  const src = () => document.querySelector("img")!.getAttribute("src");

  it("shows the cover, or the thumbnail until it has one", async () => {
    await show(<FileCover file={file} />);
    expect(src()).toBe("/img/covers/f3.jpg");
    await show(<FileCover file={{ ...file, cover: undefined }} />);
    expect(src()).toBe(PLACEHOLDER_THUMBNAIL_URL);
  });
});

describe("MoreForProduct", () => {
  it("links to each document and to all the product's", async () => {
    await show(<MoreForProduct more={{ page: f3, files: [file] }} docTypes={{ "service-manual": "Service Manual" }} />);
    expect([...document.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(["/products/nikon/f3/", "/files/f3/"]);
    expect(document.querySelector(".makeAll")!.textContent!.trim()).toBe("All 2 documents");
    expect(document.querySelector(".searchDetail")!.textContent).toBe("Service Manual");
  });
});

describe("the reader", () => {
  beforeEach(async () => {
    await show(<div><FileCover file={file} /><FileButtons file={file} /></div>);
    Element.prototype.scrollIntoView = () => {};
    // Served to browsers as it is, so it's run here as a script, not imported
    new Function(readFileSync(resolve(__dirname, "../site/static/js/ia-embed.js"), "utf8"))();
  });
  const click = (selector: string, init: MouseEventInit = {}) => {
    const event = new MouseEvent("click", { bubbles: true, cancelable: true, ...init });
    document.querySelector(selector)!.dispatchEvent(event);
    return event;
  };

  it.each([".fileCover-link", ".fileRead"])("opens in the cover's place from %s", (link) => {
    expect(document.querySelector("iframe")).toBeNull();
    expect(click(link).defaultPrevented).toBe(true);
    expect(document.querySelector(".fileCover-reading iframe")!.getAttribute("src")).toBe(file.embedUrl);
    expect(document.querySelector(".fileRead")).toBeNull();
    expect(document.querySelector(".fileDownload")!.textContent).toContain("2.9 MB");
  });

  it("leaves a click for a new tab to go to the Internet Archive", () => {
    document.addEventListener("click", (e) => e.preventDefault(), { once: true });
    click(".fileRead", { metaKey: true });
    expect(document.querySelector("iframe")).toBeNull();
    expect(document.querySelector(".fileRead")!.getAttribute("href")).toBe(file.detailsUrl);
  });
});
