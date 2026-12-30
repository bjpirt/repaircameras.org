import { describe, expect, it } from "vitest";
import { jsxToString } from "jsx-async-runtime";
import type PageMetadata from "../lib/types/PageMetadata";
import Breadcrumbs from "./Breadcrumbs";

const page = (url: string, data: Record<string, unknown>) => ({ page: { url }, data }) as unknown as PageMetadata;
const pages = [
  page("/", { title: "Home" }),
  page("/film-cameras/", { title: "Film cameras" }),
  page("/film-cameras/nikon/", { title: "Nikon" }),
  page("/files/f2-manual/", { title: "F2 Manual" }),
  page("/products/nikon/f2/", {
    title: "Nikon F2",
    breadcrumb: "F2",
    trail: [{ title: "Film cameras", url: "/film-cameras/" }],
  }),
];

const trail = async (url: string, allPages = pages) => {
  document.body.innerHTML = await jsxToString(<Breadcrumbs page={{ url }} allPages={allPages} />);
  return [...document.querySelectorAll("li")].map((li) => li.textContent);
};

describe("Breadcrumbs", () => {
  it("follows the page's URL up to the home page", async () => {
    expect(await trail("/film-cameras/nikon/")).toEqual(["Home", "Film cameras", "Nikon"]);
  });

  it("links to every page above, but not to the page itself", async () => {
    await trail("/film-cameras/nikon/");
    expect([...document.querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(["/", "/film-cameras/"]);
    expect(document.querySelector("[aria-current=page]")!.textContent).toBe("Nikon");
  });

  it("starts from the home page when there's no page above", async () => {
    expect(await trail("/files/f2-manual/")).toEqual(["Home", "F2 Manual"]);
  });

  it("uses the page's own trail and shorter name", async () => {
    expect(await trail("/products/nikon/f2/")).toEqual(["Home", "Film cameras", "F2"]);
  });

  it("uses the pages it's given, as a rebuild has a new list", async () => {
    await trail("/film-cameras/nikon/");
    const renamed = pages.map((p) => (p.page.url === "/film-cameras/" ? page("/film-cameras/", { title: "Film" }) : p));
    expect(await trail("/film-cameras/nikon/", renamed)).toEqual(["Home", "Film", "Nikon"]);
  });
});
