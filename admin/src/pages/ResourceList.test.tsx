import { describe, it, expect } from "vitest";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ResourceList from "./ResourceList";
import { indexedFile, renderRoutes, testIndex } from "../test-utils";

const index = testIndex({
  files: [
    indexedFile({ id: "nikon-fe-manual", title: "Nikon FE Service Manual", hasThumbnail: true }),
    indexedFile({ id: "pentax-mx-parts", title: "Pentax MX Parts List", hasThumbnail: false }),
  ],
});

const routes = [
  { path: "/files", element: <ResourceList kind="files" /> },
  { path: "/links", element: <ResourceList kind="links" /> },
];

describe("ResourceList", () => {
  it("lists files with links to edit them", () => {
    renderRoutes(routes, "/files", { index });
    expect(screen.getByRole("link", { name: "Nikon FE Service Manual" })).toHaveAttribute("href", "/files/nikon-fe-manual");
    expect(screen.getByRole("link", { name: "Pentax MX Parts List" })).toBeInTheDocument();
  });

  it("searches by title", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/files", { index });

    await user.type(screen.getByLabelText("Search files"), "pentax parts");

    expect(screen.queryByRole("link", { name: "Nikon FE Service Manual" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pentax MX Parts List" })).toBeInTheDocument();
  });

  it("lists links", () => {
    renderRoutes(routes, "/links", { index });
    expect(screen.getByRole("link", { name: "Nikon FE teardown" })).toHaveAttribute("href", "/links/nikon-fe-video");
  });
});
