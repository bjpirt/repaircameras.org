import { describe, it, expect, vi, beforeEach } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import FileEditor from "./FileEditor";
import { fakeDraft, indexedItem, renderRoutes, testIndex } from "../test-utils";
import type { DraftContextValue } from "../drafts/DraftContext";
import type { FileChange } from "../services/github";
import { fetchIaEntry, fileUsageChanges } from "../services/github-content";
import { lookUpArchiveItem } from "../services/archive";

const draftState = vi.hoisted(() => ({ current: null as DraftContextValue | null }));
vi.mock("../drafts/DraftContext", () => ({ useDraft: () => draftState.current }));

vi.mock("../services/github-content", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/github-content")>()),
  fetchIaEntry: vi.fn(),
  fileUsageChanges: vi.fn(),
}));

vi.mock("../services/archive", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../services/archive")>()),
  lookUpArchiveItem: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const index = testIndex({
  items: [
    indexedItem({ manufacturerSlug: "nikon", slug: "fe", manufacturer: "Nikon", model: "FE", relatedArchives: ["fe-manual"] }),
    indexedItem({ manufacturerSlug: "nikon", slug: "fm", manufacturer: "Nikon", model: "FM" }),
  ],
  files: [{ id: "fe-manual", title: "Nikon FE Manual", hasThumbnail: false }],
  publications: [{ id: "spt-journal", title: "SPT Journal" }],
});

const routes = [{ path: "/files/:id", element: <FileEditor /> }];

const saved = () => {
  const [changes, message] = vi.mocked(draftState.current!.saveChanges).mock.calls[0];
  return { changes: changes as FileChange[], message };
};

beforeEach(() => {
  draftState.current = fakeDraft();
  vi.mocked(fetchIaEntry).mockReset().mockResolvedValue({
    identifier: "repaircameras-fe-manual",
    file: "fe-manual.pdf",
    title: "Nikon FE Manual",
    size: 2048,
  });
  vi.mocked(fileUsageChanges).mockReset().mockResolvedValue([]);
  vi.mocked(lookUpArchiveItem).mockReset();
});

describe("FileEditor", () => {
  it("shows the file and the pages listing it", async () => {
    renderRoutes(routes, "/files/fe-manual", { index });

    expect(await screen.findByDisplayValue("Nikon FE Manual")).toBeInTheDocument();
    expect(screen.getByDisplayValue("repaircameras-fe-manual")).toBeInTheDocument();
    expect(screen.getByText("Nikon FE (camera)")).toBeInTheDocument();
    expect(screen.queryByText(/waiting to be uploaded/)).not.toBeInTheDocument();
  });

  it("saves its details to the draft", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/files/fe-manual", { index });
    await user.type(await screen.findByLabelText("Description"), "Covers the FE and FE2");

    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    const { changes, message } = saved();
    expect(message).toBe("Update file: Nikon FE Manual");
    expect(JSON.parse((changes[0] as { text: string }).text)).toEqual({
      identifier: "repaircameras-fe-manual",
      file: "fe-manual.pdf",
      title: "Nikon FE Manual",
      description: "Covers the FE and FE2",
      size: 2048,
    });
  });

  it("lists the file on more pages and takes it off others", async () => {
    const user = userEvent.setup();
    const pageChange = { path: "site/cameras/nikon/fm.md", text: "---\n---\n" };
    vi.mocked(fileUsageChanges).mockResolvedValue([pageChange]);
    renderRoutes(routes, "/files/fe-manual", { index });

    await user.type(await screen.findByPlaceholderText("Search cameras and lenses to list it on..."), "FM");
    await user.click(screen.getByRole("button", { name: "Nikon FM (camera)" }));
    await user.click(screen.getByLabelText("Remove Nikon FE (camera)"));
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(fileUsageChanges).toHaveBeenCalledWith("test-token", { owner: "test-owner", ref: "main" }, "fe-manual", {
      attach: [{ section: "cameras", manufacturerSlug: "nikon", slug: "fm" }],
      detach: [{ section: "cameras", manufacturerSlug: "nikon", slug: "fe" }],
    });
    expect(saved().changes).toContainEqual(pageChange);
  });

  it("finishes a shared file once it's uploaded", async () => {
    const user = userEvent.setup();
    vi.mocked(fetchIaEntry).mockResolvedValue({ identifier: "", file: "", title: "Shared Manual" });
    vi.mocked(lookUpArchiveItem).mockResolvedValue({
      identifier: "repaircameras-shared-manual",
      file: "shared-manual.pdf",
      title: "Whatever archive.org calls it",
      size: 4096,
    });
    renderRoutes(routes, "/files/shared-manual", { index });

    expect(await screen.findByText(/waiting to be uploaded/)).toBeInTheDocument();
    await user.type(
      screen.getByPlaceholderText("https://archive.org/details/..."),
      "https://archive.org/details/repaircameras-shared-manual",
    );
    await user.click(screen.getByText("Look up"));
    expect(await screen.findByDisplayValue("repaircameras-shared-manual")).toBeInTheDocument();
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(JSON.parse((saved().changes[0] as { text: string }).text)).toEqual({
      identifier: "repaircameras-shared-manual",
      file: "shared-manual.pdf",
      title: "Shared Manual",
      size: 4096,
    });
  });

  it("sets publication issue details", async () => {
    const user = userEvent.setup();
    renderRoutes(routes, "/files/fe-manual", { index });

    await user.selectOptions(await screen.findByLabelText("Publication"), "spt-journal");
    await user.type(screen.getByLabelText("Date"), "1980-05");
    await user.type(screen.getByLabelText("Issue"), "May-June");
    await user.click(screen.getByText("Save to draft"));

    await waitFor(() => expect(draftState.current!.saveChanges).toHaveBeenCalled());
    expect(JSON.parse((saved().changes[0] as { text: string }).text)).toMatchObject({
      publication: "spt-journal",
      date: "1980-05",
      issue: "May-June",
    });
  });

  it("shows why a file couldn't be loaded", async () => {
    vi.mocked(fetchIaEntry).mockRejectedValue(new Error("There's no file entry at site/_data/ia/nope.json"));
    renderRoutes(routes, "/files/nope", { index });
    expect(await screen.findByText("There's no file entry at site/_data/ia/nope.json")).toBeInTheDocument();
  });
});
