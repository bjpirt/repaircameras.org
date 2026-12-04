import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { parseFrontmatter } from "@shared/frontmatter";
import { ItemPageSchema } from "@shared/types/itemPage";
import ItemEditor from "./ItemEditor";
import { fakeDraft, renderRoutes, testIndex } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import type { FileChange } from "../services/github";
import { fetchItemPage, pathExists } from "../services/github-content";
import { lookUpArchiveItem } from "../services/archive";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchItemPage: vi.fn(),
  pathExists: vi.fn(),
}));

vi.mock("../services/archive", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/archive")>()),
  lookUpArchiveItem: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const nikonFe = ItemPageSchema.parse({
  manufacturer: "Nikon",
  model: "FE",
  body: "A classic SLR.",
  relatedLinks: [],
  relatedArchives: ["nikon-fe-parts-list"],
  aliases: ["FE Black"],
  troubleshooting: [],
  otherFrontmatter: { layout: "item.11ty.tsx", tags: ["cameras"], custom: "kept" },
});

const editorRoutes = [
  { path: "/:section/new", element: <ItemEditor section="cameras" /> },
  { path: "/cameras/:manufacturer/:model", element: <ItemEditor section="cameras" /> },
  { path: "/lenses/:manufacturer/:model", element: <ItemEditor section="lenses" /> },
  { path: "/lenses/new", element: <ItemEditor section="lenses" /> },
];

// What the editor saved to the draft
function savedChanges() {
  const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
  const rawAt = (path: string) => {
    const change = (changes as FileChange[]).find((c) => c.path === path);
    if (!change || !("text" in change)) throw new Error(`Nothing saved at ${path}`);
    return change.text;
  };
  return {
    paths: (changes as FileChange[]).map((c) => c.path),
    message,
    textAt: (path: string) => parseFrontmatter(rawAt(path)),
    jsonAt: (path: string) => JSON.parse(rawAt(path)),
  };
}

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchItemPage).mockReset().mockResolvedValue(nikonFe);
  vi.mocked(pathExists).mockReset().mockResolvedValue(false);
  vi.mocked(lookUpArchiveItem).mockReset();
});

describe("ItemEditor — existing page", () => {
  it("loads the page from the draft", async () => {
    draftState.current = fakeDraft({ source: { owner: "contributor", ref: "draft/x" } });
    renderRoutes(editorRoutes, "/cameras/nikon/fe");

    expect(await screen.findByDisplayValue("FE")).toBeInTheDocument();
    expect(screen.getByText("Edit camera page")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Nikon" })).toHaveAttribute("href", "/cameras/nikon");
    expect(screen.getByText("FE Black")).toBeInTheDocument();
    expect(screen.queryByLabelText("Page address")).not.toBeInTheDocument();
    expect(fetchItemPage).toHaveBeenCalledWith(
      "test-token",
      { owner: "contributor", ref: "draft/x" },
      { section: "cameras", manufacturerSlug: "nikon", slug: "fe" },
    );
  });

  it("saves an edit to the draft, keeping fields the editor doesn't show", async () => {
    const user = userEvent.setup();
    renderRoutes(editorRoutes, "/cameras/nikon/fe");
    await user.type(await screen.findByLabelText("Description"), " Built 1978-1983.");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const saved = savedChanges();
    expect(saved.message).toBe("Update camera: Nikon FE");
    expect(saved.paths).toEqual(["site/cameras/nikon/fe.md"]);
    expect(saved.textAt("site/cameras/nikon/fe.md")).toEqual({
      attributes: {
        layout: "item.11ty.tsx",
        tags: ["cameras"],
        custom: "kept",
        manufacturer: "Nikon",
        model: "FE",
        relatedArchives: ["nikon-fe-parts-list"],
        aliases: ["FE Black"],
      },
      body: "A classic SLR. Built 1978-1983.",
    });
    expect(await screen.findByText(/Saved to your draft\./)).toBeInTheDocument();
  });

  it("adds another name for the model", async () => {
    const user = userEvent.setup();
    renderRoutes(editorRoutes, "/cameras/nikon/fe");
    await user.type(await screen.findByLabelText("Another name"), "FE Chrome{Enter}");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(savedChanges().textAt("site/cameras/nikon/fe.md").attributes.aliases).toEqual(["FE Black", "FE Chrome"]);
  });

  it("saves a lens page as a lens", async () => {
    const user = userEvent.setup();
    vi.mocked(fetchItemPage).mockResolvedValue({
      ...nikonFe,
      manufacturer: "Canon",
      model: "EF 24mm f/2.8",
      otherFrontmatter: { layout: "item.11ty.tsx", tags: ["lenses"] },
    });
    renderRoutes(editorRoutes, "/lenses/canon/ef-24mm-f2-8");
    await user.type(await screen.findByLabelText("Description"), " Sharp.");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const saved = savedChanges();
    expect(saved.message).toBe("Update lens: Canon EF 24mm f/2.8");
    expect(saved.textAt("site/lenses/canon/ef-24mm-f2-8.md").attributes.tags).toEqual(["lenses"]);
  });

  it("tells the draft about unsaved changes", async () => {
    const user = userEvent.setup();
    renderRoutes(editorRoutes, "/cameras/nikon/fe");
    await user.type(await screen.findByLabelText("Description"), "!");

    expect(draftState.current!.setHasUnsavedEdits).toHaveBeenLastCalledWith(true);
    expect(screen.getByText("Unsaved changes")).toBeInTheDocument();
  });

  it("shows why a page couldn't be loaded", async () => {
    vi.mocked(fetchItemPage).mockRejectedValue(new Error("There's no page at site/cameras/nikon/nope.md"));
    renderRoutes(editorRoutes, "/cameras/nikon/nope");

    expect(await screen.findByText("There's no page at site/cameras/nikon/nope.md")).toBeInTheDocument();
  });

  it("shows why a save failed", async () => {
    const user = userEvent.setup();
    draftState.current = fakeDraft({ saveChanges: vi.fn().mockRejectedValue(new Error("Failed to create fork: 403")) });
    renderRoutes(editorRoutes, "/cameras/nikon/fe");
    await user.type(await screen.findByLabelText("Description"), "!");

    await user.click(screen.getByText("Save to draft"));

    expect(await screen.findByText("Failed to create fork: 403")).toBeInTheDocument();
  });
});

describe("ItemEditor — new page", () => {
  const newPageRoutes = [
    ...editorRoutes.filter((r) => r.path !== "/cameras/:manufacturer/:model"),
    { path: "/cameras/:manufacturer/:model", element: <p>Now editing the new page</p> },
  ];

  async function fillIn(user: ReturnType<typeof userEvent.setup>, model: string) {
    await user.type(screen.getByLabelText("Model"), model);
  }

  it("suggests the address from the model and creates the page", async () => {
    const user = userEvent.setup();
    renderRoutes(newPageRoutes, "/cameras/new");

    await user.selectOptions(screen.getByLabelText("Manufacturer"), "pentax");
    await fillIn(user, "K1000");
    expect(screen.getByLabelText("Page address")).toHaveValue("k1000");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const saved = savedChanges();
    expect(saved.message).toBe("Add camera: Pentax K1000");
    expect(saved.paths).toEqual(["site/cameras/pentax/k1000.md"]);
    expect(saved.textAt("site/cameras/pentax/k1000.md").attributes).toMatchObject({
      tags: ["cameras"],
      manufacturer: "Pentax",
      model: "K1000",
    });
    expect(pathExists).toHaveBeenCalledWith("test-token", { owner: "test-owner", ref: "main" }, "site/cameras/pentax/k1000.md");
    expect(await screen.findByText("Now editing the new page")).toBeInTheDocument();
  });

  it("creates a new manufacturer along with the page", async () => {
    const user = userEvent.setup();
    renderRoutes(newPageRoutes, "/lenses/new");

    await user.selectOptions(screen.getByLabelText("Manufacturer"), "A new manufacturer…");
    await user.type(screen.getByLabelText("New manufacturer's name"), "Tamron");
    await fillIn(user, "SP 90mm f/2.5");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const saved = savedChanges();
    expect(saved.paths).toEqual(["site/lenses/tamron/sp-90mm-f2-5.md", "site/lenses/tamron/index.md"]);
    expect(saved.textAt("site/lenses/tamron/index.md").attributes).toMatchObject({
      manufacturer: "Tamron",
      itemCollection: "lenses",
    });
  });

  it("starts with the manufacturer from the address chosen", async () => {
    renderRoutes(newPageRoutes, "/cameras/new?manufacturer=nikon");
    await waitFor(() => expect(screen.getByLabelText("Manufacturer")).toHaveValue("nikon"));
  });

  it("won't create a page at an address that's already taken", async () => {
    const user = userEvent.setup();
    renderRoutes(newPageRoutes, "/cameras/new");

    await user.selectOptions(screen.getByLabelText("Manufacturer"), "nikon");
    await fillIn(user, "FE");
    await user.click(screen.getByText("Save to draft"));

    expect(await screen.findByText('There\'s already a page at "nikon/fe"')).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });

  it("checks GitHub for pages added since the last deploy", async () => {
    const user = userEvent.setup();
    vi.mocked(pathExists).mockResolvedValue(true);
    renderRoutes(newPageRoutes, "/cameras/new");

    await user.selectOptions(screen.getByLabelText("Manufacturer"), "pentax");
    await fillIn(user, "LX");
    await user.click(screen.getByText("Save to draft"));

    expect(await screen.findByText("There's already a page at pentax/lx")).toBeInTheDocument();
    expect(draftState.current!.saveChanges).not.toHaveBeenCalled();
  });
});

describe("ItemEditor — files", () => {
  const withFiles = testIndex({
    files: [{ id: "nikon-fe-parts-list", title: "Nikon FE Parts List", hasThumbnail: true }],
  });

  it("attaches a file the site already has", async () => {
    const user = userEvent.setup();
    vi.mocked(fetchItemPage).mockResolvedValue({ ...nikonFe, relatedArchives: [] });
    renderRoutes(editorRoutes, "/cameras/nikon/fe", { index: withFiles });

    await user.type(await screen.findByPlaceholderText("Search files on the site..."), "parts");
    await user.click(screen.getByRole("button", { name: "Nikon FE Parts List" }));
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(savedChanges().textAt("site/cameras/nikon/fe.md").attributes.relatedArchives).toEqual([
      "nikon-fe-parts-list",
    ]);
  });

  it("adds a file from its Internet Archive link", async () => {
    const user = userEvent.setup();
    vi.mocked(lookUpArchiveItem).mockResolvedValue({
      identifier: "repaircameras-nikon-fe-service-manual",
      file: "nikon-fe-service-manual.pdf",
      title: "Nikon FE Service Manual",
      size: 2048,
    });
    renderRoutes(editorRoutes, "/cameras/nikon/fe", { index: withFiles });

    await user.click(await screen.findByText("+ Add a file from the Internet Archive"));
    await user.type(
      screen.getByPlaceholderText("https://archive.org/details/..."),
      "https://archive.org/details/repaircameras-nikon-fe-service-manual",
    );
    await user.click(screen.getByText("Look up"));
    expect(await screen.findByDisplayValue("Nikon FE Service Manual")).toBeInTheDocument();
    expect(screen.getByDisplayValue("nikon-fe-service-manual")).toBeInTheDocument();
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const saved = savedChanges();
    expect(saved.paths).toEqual(["site/cameras/nikon/fe.md", "site/_data/ia/nikon-fe-service-manual.json"]);
    expect(saved.textAt("site/cameras/nikon/fe.md").attributes.relatedArchives).toEqual([
      "nikon-fe-parts-list",
      "nikon-fe-service-manual",
    ]);
    expect(lookUpArchiveItem).toHaveBeenCalledWith("repaircameras-nikon-fe-service-manual");
  });

  it("lists a looked-up file the site already has instead of adding it again", async () => {
    const user = userEvent.setup();
    vi.mocked(fetchItemPage).mockResolvedValue({ ...nikonFe, relatedArchives: [] });
    renderRoutes(editorRoutes, "/cameras/nikon/fe", { index: withFiles });

    await user.click(await screen.findByText("+ Add a file from the Internet Archive"));
    await user.type(
      screen.getByPlaceholderText("https://archive.org/details/..."),
      "https://archive.org/details/repaircameras-nikon-fe-parts-list",
    );
    await user.click(screen.getByText("Look up"));

    expect(await screen.findByText("Nikon FE Parts List")).toBeInTheDocument();
    expect(screen.queryByLabelText("New file 1")).not.toBeInTheDocument();
    expect(lookUpArchiveItem).not.toHaveBeenCalled();
  });

  it("explains a link that isn't from the Internet Archive", async () => {
    const user = userEvent.setup();
    renderRoutes(editorRoutes, "/cameras/nikon/fe");

    await user.click(await screen.findByText("+ Add a file from the Internet Archive"));
    await user.type(screen.getByPlaceholderText("https://archive.org/details/..."), "https://example.com/x.pdf");
    await user.click(screen.getByText("Look up"));

    expect(await screen.findByText("That doesn't look like an Internet Archive link")).toBeInTheDocument();
  });

  it("adds a shared file waiting for upload, with a note for the reviewer", async () => {
    const user = userEvent.setup();
    renderRoutes(editorRoutes, "/cameras/nikon/fe");

    await user.click(await screen.findByText("+ Add a file shared elsewhere"));
    await user.type(screen.getByPlaceholderText("https://drive.google.com/..."), "https://drive.example.com/fe-guide.pdf");
    const newFile = screen.getByLabelText("New file 1");
    await user.type(within(newFile).getByLabelText("Title"), "Nikon FE Repair Guide");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const saved = savedChanges();
    expect(saved.jsonAt("site/_data/ia/nikon-fe-repair-guide.json")).toEqual({
      identifier: "",
      file: "",
      title: "Nikon FE Repair Guide",
    });
    expect(saved.message).toBe(
      "Update camera: Nikon FE\n\n" +
        'Upload "Nikon FE Repair Guide" from https://drive.example.com/fe-guide.pdf to the Internet Archive, ' +
        'then fill in "identifier" and "file" in site/_data/ia/nikon-fe-repair-guide.json.',
    );
  });
});
