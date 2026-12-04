import { describe, it, expect, vi, beforeEach } from "vitest";
import { parseFrontmatter } from "@shared/frontmatter";
import { CameraPageSchema } from "@shared/types/cameraPage";
import { cameraPageChanges, saveCameraToForkBranch } from "./github-camera";
import { commitToBranch, type FileChange } from "./github";

vi.mock("./github", async (importOriginal) => ({
  ...(await importOriginal<typeof import("./github")>()),
  commitToBranch: vi.fn(),
}));

vi.mock("../config", () => ({
  config: { repoOwner: "test-owner", repoName: "test-repo", repoBranch: "main" },
}));

const cameraPage = CameraPageSchema.parse({
  manufacturer: "Pentax",
  model: "MX",
  body: "A compact SLR.",
  relatedFiles: [],
  relatedLinks: ["pentax-mx-video"],
  relatedArchives: ["pentax-mx-service-manual"],
  aliases: [],
  troubleshooting: [],
  otherFrontmatter: { layout: "item.11ty.tsx", tags: ["cameras"] },
});

const thumbnail = new Blob(["jpg"], { type: "image/jpeg" });

const textOf = (changes: FileChange[], path: string) => {
  const change = changes.find((c) => c.path === path);
  if (!change || !("text" in change)) throw new Error(`No text change for ${path}`);
  return change.text;
};

describe("cameraPageChanges", () => {
  it("writes the camera page", () => {
    const changes = cameraPageChanges({
      manufacturerSlug: "pentax",
      modelSlug: "mx",
      cameraPage,
      newLinks: [],
      isNewManufacturer: false,
    });

    expect(changes.map((c) => c.path)).toEqual(["site/cameras/pentax/mx.md"]);
    const { attributes, body } = parseFrontmatter(textOf(changes, "site/cameras/pentax/mx.md"));
    expect(attributes).toMatchObject({
      tags: ["cameras"],
      manufacturer: "Pentax",
      model: "MX",
      relatedArchives: ["pentax-mx-service-manual"],
    });
    expect(body).toBe("A compact SLR.");
  });

  it("adds an index page for a new manufacturer", () => {
    const changes = cameraPageChanges({
      manufacturerSlug: "pentax",
      modelSlug: "mx",
      cameraPage,
      newLinks: [],
      isNewManufacturer: true,
    });

    expect(parseFrontmatter(textOf(changes, "site/cameras/pentax/index.md")).attributes).toEqual({
      tags: "manufacturers",
      layout: "manufacturerIndex.11ty.tsx",
      manufacturer: "Pentax",
    });
  });

  it("writes each new link's JSON and thumbnail", () => {
    const changes = cameraPageChanges({
      manufacturerSlug: "pentax",
      modelSlug: "mx",
      cameraPage,
      newLinks: [
        {
          id: "pentax-mx-video",
          title: "Pentax MX teardown",
          url: "https://example.com/mx",
          description: "A full teardown",
          thumbnailBlob: thumbnail,
        },
      ],
      isNewManufacturer: false,
    });

    expect(JSON.parse(textOf(changes, "site/_data/links/pentax-mx-video.json"))).toEqual({
      title: "Pentax MX teardown",
      url: "https://example.com/mx",
      description: "A full teardown",
    });
    expect(changes).toContainEqual({ path: "site/_data/links/pentax-mx-video.jpg", binary: thumbnail });
  });
});

describe("saveCameraToForkBranch", () => {
  const save = (overrides: Partial<Parameters<typeof saveCameraToForkBranch>[2]> = {}) =>
    saveCameraToForkBranch("token", "contributor", {
      existingForkOwner: null,
      existingBranchName: null,
      newBranchName: "camera/new/pentax/mx",
      manufacturerSlug: "pentax",
      modelSlug: "mx",
      cameraPage,
      newLinks: [],
      existingManufacturers: ["pentax"],
      onProgress: () => {},
      ...overrides,
    });

  beforeEach(() => {
    vi.mocked(commitToBranch).mockReset();
    vi.mocked(commitToBranch).mockResolvedValue({ forkOwner: "contributor", branchName: "camera/new/pentax/mx" });
  });

  it("commits the page's changes and returns where they landed", async () => {
    const result = await save();

    expect(result).toEqual({ forkOwner: "contributor", branchName: "camera/new/pentax/mx" });
    const [, username, request] = vi.mocked(commitToBranch).mock.calls[0];
    expect(username).toBe("contributor");
    expect(request.newBranchName).toBe("camera/new/pentax/mx");
    expect(request.changes.map((c) => c.path)).toEqual(["site/cameras/pentax/mx.md"]);
  });

  it("names the first commit 'Add' and later ones 'Update'", async () => {
    await save();
    await save({ existingForkOwner: "contributor", existingBranchName: "camera/new/pentax/mx" });

    const messages = vi.mocked(commitToBranch).mock.calls.map(([, , request]) => request.message);
    expect(messages).toEqual(["Add camera: Pentax MX", "Update camera: Pentax MX"]);
  });

  it("creates a manufacturer index when the manufacturer isn't known yet", async () => {
    await save({ existingManufacturers: ["nikon"] });

    const [, , request] = vi.mocked(commitToBranch).mock.calls[0];
    expect(request.changes.map((c) => c.path)).toContain("site/cameras/pentax/index.md");
  });
});
