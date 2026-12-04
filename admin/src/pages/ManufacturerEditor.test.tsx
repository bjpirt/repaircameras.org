import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { parseFrontmatter } from "@shared/frontmatter";
import ManufacturerEditor, { manufacturerSaveMessage } from "./ManufacturerEditor";
import { fakeDraft, renderRoutes } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import type { FileChange } from "../services/github";
import { fetchManufacturerPage, manufacturerSaveChanges, pathExists } from "../services/github-content";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/github-content")>();
  return {
    ...actual,
    fetchManufacturerPage: vi.fn(),
    pathExists: vi.fn(),
    // Real behaviour, observed: works out the changes without reading GitHub
    // unless the name changed
    manufacturerSaveChanges: vi.fn(actual.manufacturerSaveChanges),
  };
});

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const routes = [
  { path: "/manufacturers/new", element: <ManufacturerEditor /> },
  { path: "/cameras/:manufacturer", element: <ManufacturerEditor section="cameras" /> },
  { path: "/lenses/:manufacturer", element: <ManufacturerEditor section="lenses" /> },
];

const savedChanges = () => {
  const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
  return { changes: changes as FileChange[], message };
};

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchManufacturerPage).mockReset().mockResolvedValue({
    name: "Nikon",
    body: "",
    otherFrontmatter: { tags: "manufacturers", layout: "manufacturerIndex.11ty.tsx" },
  });
  vi.mocked(pathExists).mockReset().mockResolvedValue(false);
  vi.mocked(manufacturerSaveChanges).mockClear();
});

describe("manufacturerSaveMessage", () => {
  it("describes adding, renaming and updating", () => {
    expect(manufacturerSaveMessage("lenses", "Tamron", null)).toBe("Add lens manufacturer: Tamron");
    expect(manufacturerSaveMessage("cameras", "Asahi Pentax", "Asahi")).toBe(
      "Rename camera manufacturer: Asahi to Asahi Pentax",
    );
    expect(manufacturerSaveMessage("cameras", "Nikon", "Nikon")).toBe("Update camera manufacturer: Nikon");
  });
});

describe("ManufacturerEditor — existing manufacturer", () => {
  it("shows the manufacturer and its models", async () => {
    renderRoutes(routes, "/cameras/nikon");

    expect(await screen.findByDisplayValue("Nikon")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "F55" })).toHaveAttribute("href", "/cameras/nikon/f55");
    expect(screen.getByRole("link", { name: "+ Add a camera" })).toHaveAttribute(
      "href",
      "/cameras/new?manufacturer=nikon",
    );
  });

  it("saves a description change to the draft", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/cameras/nikon");
    await user.type(await screen.findByLabelText("Description"), "Japanese camera maker.");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const { changes, message } = savedChanges();
    expect(message).toBe("Update camera manufacturer: Nikon");
    expect(changes.map((c) => c.path)).toEqual(["site/cameras/nikon/index.md"]);
    expect(parseFrontmatter((changes[0] as { text: string }).text).body).toBe("Japanese camera maker.");
  });

  it("warns that a rename updates its models, and passes on the old name", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/cameras/nikon");
    const name = await screen.findByDisplayValue("Nikon");
    await user.clear(name);
    await user.type(name, "Nikon Corporation");

    expect(screen.getByText("Saving renames the manufacturer on its 2 camera pages too.")).toBeInTheDocument();
    vi.mocked(manufacturerSaveChanges).mockResolvedValueOnce([{ path: "site/cameras/nikon/index.md", text: "" }]);
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(manufacturerSaveChanges).toHaveBeenCalledWith(
      "test-token",
      { owner: "test-owner", ref: "main" },
      "cameras",
      "nikon",
      expect.objectContaining({ name: "Nikon Corporation" }),
      "Nikon",
    );
    expect(savedChanges().message).toBe("Rename camera manufacturer: Nikon to Nikon Corporation");
  });
});

describe("ManufacturerEditor — new manufacturer", () => {
  it("creates a lens manufacturer and carries on editing it at its address", async () => {
    const user = userEvent.setup();
    renderRoutes(
      [
        { path: "/manufacturers/new", element: <ManufacturerEditor /> },
        { path: "/lenses/:manufacturer", element: <p>Now editing it</p> },
      ],
      "/manufacturers/new?section=lenses",
    );

    expect(screen.getByLabelText("Makes")).toHaveValue("lenses");
    await user.type(screen.getByLabelText("Name"), "Tamron");
    expect(screen.getByLabelText("Address")).toHaveValue("tamron");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const { changes, message } = savedChanges();
    expect(message).toBe("Add lens manufacturer: Tamron");
    expect(parseFrontmatter((changes[0] as { text: string }).text).attributes).toMatchObject({
      manufacturer: "Tamron",
      itemCollection: "lenses",
    });
    expect(await screen.findByText("Now editing it")).toBeInTheDocument();
  });

  it("won't create a manufacturer that already exists", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/manufacturers/new");

    await user.type(screen.getByLabelText("Name"), "Pentax");
    await user.click(screen.getByText("Save to draft"));

    expect(await screen.findByText('There\'s already a manufacturer at "pentax"')).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });
});
