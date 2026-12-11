import { describe, it, expect } from "vitest";
import { screen } from "@testing-library/react";
import FileEditor from "./FileEditor";
import { indexedFile, renderRoutes, testIndex } from "../test-utils";

const routes = [{ path: "/files/:id", element: <FileEditor /> }];

describe("FileEditor", () => {
  it("shows a document, where it is on the archive and the products listing it", async () => {
    renderRoutes(routes, "/files/nikon-fe-manual");
    expect(await screen.findByRole("heading", { name: "Nikon FE Service Manual" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "repaircameras-nikon-fe-manual" })).toHaveAttribute(
      "href",
      "https://archive.org/details/repaircameras-nikon-fe-manual",
    );
    expect(screen.getByRole("link", { name: "Nikon FE" })).toHaveAttribute("href", "/products/nikon/fe");
    expect(screen.getByText(/corrected there/)).toBeInTheDocument();
  });

  it("lists the products it covers and those it's related to", async () => {
    renderRoutes(routes, "/files/md-12-manual", {
      index: testIndex({
        files: [indexedFile({ id: "md-12-manual", title: "Nikon MD-12 Manual", related: ["nikon/fe"] })],
      }),
    });
    expect(await screen.findByText("This file covers no product.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Related to" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nikon FE" })).toHaveAttribute("href", "/products/nikon/fe");
  });

  it("says a file about no product is in the Library", async () => {
    renderRoutes(routes, "/files/bellows", {
      index: testIndex({ files: [indexedFile({ id: "bellows", title: "Replacement Bellows", library: true })] }),
    });
    expect(
      await screen.findByText("This file covers no product, so the site lists it in the Library."),
    ).toBeInTheDocument();
  });

  it("explains a file the site doesn't have", async () => {
    renderRoutes(routes, "/files/nope");
    expect(await screen.findByText(`There's no file called "nope" on the site.`)).toBeInTheDocument();
  });
});
