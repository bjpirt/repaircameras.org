import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { appRoutes } from "./App";
import { testIndex } from "./test-utils";
import { fetchMakeRecord, fetchProductRecord } from "./services/github-content";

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
  fetchMakeRecord: vi.fn(),
  fetchProductRecord: vi.fn(),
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
  it("opens on the product list", async () => {
    const router = renderAt("/");
    expect(await screen.findByRole("link", { name: "Nikon" })).toHaveAttribute("href", "/products/nikon");
    expect(router.state.location.pathname).toBe("/products");
  });

  it("edits a make at its site address", async () => {
    vi.mocked(fetchMakeRecord).mockResolvedValue({ name: "Canon", aliases: [], body: "" });
    renderAt("/products/canon");

    expect(await screen.findByText("Edit make")).toBeInTheDocument();
    expect(fetchMakeRecord).toHaveBeenCalledWith("test-token", expect.anything(), "canon");
  });

  it("edits a product at its site address", async () => {
    vi.mocked(fetchProductRecord).mockResolvedValue({
      model: "FE",
      productType: "film-cameras",
      aliases: [],
      relatedLinks: [],
      troubleshooting: [],
      body: "",
    });
    renderAt("/products/nikon/fe");

    expect(await screen.findByText("Edit product")).toBeInTheDocument();
    expect(fetchProductRecord).toHaveBeenCalledWith("test-token", expect.anything(), "nikon/fe");
  });

  it("sends the old camera and lens addresses to the products", async () => {
    const router = renderAt("/cameras/nikon/fe");
    expect(await screen.findByRole("link", { name: "Nikon" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/products");
  });

  it("shows files at their site address", async () => {
    renderAt("/files/nikon-fe-manual");
    expect(await screen.findByRole("heading", { name: "Nikon FE Service Manual" })).toBeInTheDocument();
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
    vi.mocked(fetchProductRecord).mockResolvedValue({
      model: "FE", productType: "film-cameras", aliases: [], relatedLinks: [], troubleshooting: [], body: "",
    });
    sessionStorage.setItem("rc_admin_return_to", "/products/nikon/fe");
    const router = renderAt("/");

    expect(await screen.findByText("Edit product")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/products/nikon/fe");
    expect(sessionStorage.getItem("rc_admin_return_to")).toBeNull();
  });

  it("shows nothing for an unknown address", async () => {
    renderAt("/tutorials/om10");
    expect(await screen.findByText("There's nothing here.")).toBeInTheDocument();
  });
});
