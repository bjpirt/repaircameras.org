import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ProductEditor from "./ProductEditor";
import { fakeDraft, indexedFile, renderRoutes, testIndex } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import { fetchProductRecord } from "../services/github-content";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchProductRecord: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const routes = [
  { path: "/products/:make/:model", element: <ProductEditor /> },
  { path: "/files/:id", element: <p>File page</p> },
];

const savedText = () => {
  const [changes] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
  const change = changes.find((c) => c.path === "data/products/nikon/fe.md");
  return change && "text" in change ? change.text : "";
};

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchProductRecord).mockReset().mockResolvedValue({
    model: "FE",
    productType: "film-cameras",
    aliases: [],
    relatedLinks: [],
    troubleshooting: [],
    body: "A mechanical SLR.",
  });
});

describe("ProductEditor", () => {
  it("saves the edited record", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    const body = await screen.findByLabelText("Description");
    await user.type(body, " Made from 1978.");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
    expect(message).toBe("Update product: Nikon FE");
    expect(changes.map((c) => c.path)).toEqual(["data/products/nikon/fe.md"]);
    expect(savedText()).toBe("---\nmodel: FE\nproductType: film-cameras\n---\n\nA mechanical SLR. Made from 1978.\n");
  });

  it("reclassifies the product", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.selectOptions(await screen.findByLabelText("Product type"), "camera-accessories");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(savedText()).toContain("productType: camera-accessories");
  });

  it("sets a camera's style, film and mount", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.click(await screen.findByLabelText("SLR"));
    await user.click(screen.getByLabelText("35mm / 135"));
    await user.type(screen.getByLabelText("Search lens mounts..."), "nikon");
    await user.click(screen.getByRole("button", { name: "Nikon F" }));
    expect(screen.queryByLabelText("Focal length (mm)")).not.toBeInTheDocument();
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(savedText()).toContain("styles:\n  - slr\nfilm:\n  - 35mm\nmounts:\n  - nikon-f\n");
  });

  it("finds a mount by its note", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.type(await screen.findByLabelText("Search lens mounts..."), "FL and R");
    expect(screen.getByRole("button", { name: /Canon FD/ })).toBeInTheDocument();
  });

  it("offers a lens's fields when it becomes a lens, and says what saving removes", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.click(await screen.findByLabelText("SLR"));
    await user.selectOptions(screen.getByLabelText("Product type"), "lenses");
    expect(screen.getByRole("status")).toHaveTextContent("doesn't have: SLR.");
    expect(screen.queryByLabelText("35mm / 135")).not.toBeInTheDocument();
    await user.click(screen.getByLabelText("Zoom"));
    await user.type(screen.getByLabelText("Focal length (mm)"), "35");
    await user.type(screen.getByLabelText(/^Longest focal length/), "70");
    await user.type(screen.getByLabelText(/^Maximum aperture/), "3.5");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(savedText()).toContain("styles:\n  - zoom\nfocalLength:\n  min: 35\n  max: 70\nmaxAperture: 3.5\n");
  });

  it("has no specifications for a type without any", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.selectOptions(await screen.findByLabelText("Product type"), "camera-accessories");
    expect(screen.queryByRole("heading", { name: "Specifications" })).not.toBeInTheDocument();
  });

  it("adds an existing link and other names", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.type(await screen.findByPlaceholderText("Search links on the site..."), "teardown");
    await user.click(await screen.findByText("Nikon FE teardown"));
    await user.type(screen.getByLabelText("Another name"), "FE Black{Enter}");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(savedText()).toContain("aliases:\n  - FE Black\nrelatedLinks:\n  - nikon-fe-video\n");
  });

  it("lists the documents that list it, linking to each", async () => {
    renderRoutes(routes, "/products/nikon/fe");
    expect(await screen.findByRole("link", { name: "Nikon FE Service Manual" })).toHaveAttribute(
      "href",
      "/files/nikon-fe-manual",
    );
  });

  it("lists the documents related to it under their own heading", async () => {
    renderRoutes(routes, "/products/nikon/fe", {
      index: testIndex({
        files: [
          indexedFile({ id: "nikon-fe-manual", title: "Nikon FE Service Manual", products: ["nikon/fe"] }),
          indexedFile({ id: "md-12-manual", title: "Nikon MD-12 Manual", related: ["nikon/fe"] }),
        ],
      }),
    });
    expect(await screen.findByRole("heading", { name: "Related documents" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nikon MD-12 Manual" })).toHaveAttribute("href", "/files/md-12-manual");
  });

  it("requires a model", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/products/nikon/fe");
    await user.clear(await screen.findByDisplayValue("FE"));
    await user.click(screen.getByText("Save to draft"));
    expect(await screen.findByText("Model is required")).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });

  it("explains a product that doesn't exist", async () => {
    vi.mocked(fetchProductRecord).mockRejectedValue(new Error("There's no product at data/products/nikon/zz.md"));
    renderRoutes(routes, "/products/nikon/zz");
    expect(await screen.findByText("There's no product at data/products/nikon/zz.md")).toBeInTheDocument();
  });
});
