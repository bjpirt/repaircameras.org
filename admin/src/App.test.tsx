import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { appRoutes } from "./App";
import { testIndex } from "./test-utils";
import { fetchIaEntry, fetchItemPage, fetchManufacturerPage } from "./services/github-content";

vi.mock("./hooks/useAuth", () => ({
  useAuth: () => ({
    state: {
      status: "authenticated",
      token: "test-token",
      user: { login: "contributor", avatar_url: "", name: null },
      canPushDirectly: false,
    },
    login: vi.fn(),
    logout: vi.fn(),
  }),
}));

vi.mock("./services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./services/github-content")>()),
  fetchItemPage: vi.fn(),
  fetchManufacturerPage: vi.fn(),
  fetchIaEntry: vi.fn(),
}));

vi.mock("./config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

function renderAt(path: string) {
  const router = createMemoryRouter(appRoutes, { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}

beforeEach(() => {
  localStorage.clear();
  sessionStorage.clear();
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: () => Promise.resolve(testIndex()) }));
});

describe("admin routes", () => {
  it("opens on the camera list", async () => {
    const router = renderAt("/");
    expect(await screen.findByRole("link", { name: "New camera" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/cameras");
  });

  it("edits a manufacturer at its site address", async () => {
    vi.mocked(fetchManufacturerPage).mockResolvedValue({ name: "Canon", body: "", otherFrontmatter: {} });
    renderAt("/lenses/canon");

    expect(await screen.findByText("Edit lens manufacturer")).toBeInTheDocument();
    expect(fetchManufacturerPage).toHaveBeenCalledWith("test-token", expect.anything(), "lenses", "canon");
  });

  it("edits a camera or lens page at its site address", async () => {
    vi.mocked(fetchItemPage).mockResolvedValue({
      manufacturer: "Nikon",
      model: "FE",
      body: "",
      aliases: [],
      relatedLinks: [],
      relatedArchives: [],
      troubleshooting: [],
      otherFrontmatter: {},
    });
    renderAt("/cameras/nikon/fe");

    expect(await screen.findByText("Edit camera page")).toBeInTheDocument();
  });

  it("creates new pages and manufacturers", async () => {
    renderAt("/lenses/new");
    expect(await screen.findByText("New lens page")).toBeInTheDocument();
  });

  it("lists and edits files at their site address", async () => {
    vi.mocked(fetchIaEntry).mockResolvedValue({ identifier: "x", file: "x.pdf", title: "Nikon FE Manual" });
    renderAt("/files/nikon-fe-manual");
    expect(await screen.findByText("Edit file")).toBeInTheDocument();
    expect(fetchIaEntry).toHaveBeenCalledWith("test-token", expect.anything(), "nikon-fe-manual");
  });

  it("lists links", async () => {
    renderAt("/links");
    expect(await screen.findByRole("link", { name: "Nikon FE teardown" })).toBeInTheDocument();
  });

  it("lists publications", async () => {
    renderAt("/publications");
    expect(await screen.findByRole("link", { name: "New publication" })).toHaveAttribute("href", "/publications/new");
  });

  it("goes back to the page being opened once signed in", async () => {
    sessionStorage.setItem("rc_admin_return_to", "/lenses/new");
    const router = renderAt("/");

    expect(await screen.findByText("New lens page")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/lenses/new");
    expect(sessionStorage.getItem("rc_admin_return_to")).toBeNull();
  });

  it("shows nothing for an unknown section", async () => {
    renderAt("/tutorials/om10");
    expect(await screen.findByText("There's nothing here.")).toBeInTheDocument();
  });
});
