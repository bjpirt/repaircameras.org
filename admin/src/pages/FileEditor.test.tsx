import { describe, it, expect } from "vitest";
import { screen } from "@testing-library/react";
import FileEditor from "./FileEditor";
import { renderRoutes } from "../test-utils";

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

  it("explains a file the site doesn't have", async () => {
    renderRoutes(routes, "/files/nope");
    expect(await screen.findByText(`There's no file called "nope" on the site.`)).toBeInTheDocument();
  });
});
