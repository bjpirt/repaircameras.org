import { describe, it, expect } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ContentList from "./ContentList";
import { renderRoutes } from "../test-utils";

const routes = [
  { path: "/cameras", element: <ContentList section="cameras" /> },
  { path: "/lenses", element: <ContentList section="lenses" /> },
];

describe("ContentList", () => {
  it("lists a section's manufacturers and their models with links to edit them", () => {
    renderRoutes(routes, "/cameras");

    expect(screen.getByRole("link", { name: "Nikon" })).toHaveAttribute("href", "/cameras/nikon");
    expect(screen.getByRole("link", { name: /^FE$/ })).toHaveAttribute("href", "/cameras/nikon/fe");
    expect(screen.getByRole("link", { name: /F55/ })).toHaveTextContent("N55");
    expect(screen.queryByText("EF 24mm f/2.8")).not.toBeInTheDocument();
  });

  it("offers to add a page or manufacturer in the section", () => {
    renderRoutes(routes, "/lenses");

    expect(screen.getByRole("link", { name: "New lens" })).toHaveAttribute("href", "/lenses/new");
    expect(screen.getByRole("link", { name: "New manufacturer" })).toHaveAttribute(
      "href",
      "/manufacturers/new?section=lenses",
    );
    expect(screen.getByRole("link", { name: "EF 24mm f/2.8" })).toBeInTheDocument();
  });

  it("switches between sections", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/cameras");

    await user.click(within(screen.getByRole("navigation", { name: "Sections" })).getByText("Lenses"));

    expect(screen.getByRole("link", { name: "EF 24mm f/2.8" })).toBeInTheDocument();
  });

  it("searches by model, other name or manufacturer", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/cameras");
    const search = screen.getByLabelText("Search cameras");

    await user.type(search, "n55");
    expect(screen.getByRole("link", { name: /F55/ })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /^FE$/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Pentax" })).not.toBeInTheDocument();

    await user.clear(search);
    await user.type(search, "leica");
    expect(screen.getByText("Nothing matches your search.")).toBeInTheDocument();
  });
});
