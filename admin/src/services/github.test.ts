import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  checkPushAccess,
  ensureFork,
  listForkBranches,
  syncFork,
  getRefSha,
  getCommitTreeSha,
  createGitBlob,
  createTree,
  createCommit,
  createRef,
  updateRef,
  createPullRequest,
} from "./github";

vi.mock("../config", () => ({
  config: {
    githubClientId: "test-client-id",
    tokenEndpoint: "http://localhost:8788/token",
    redirectUri: "http://localhost:5173/admin/",
    repoOwner: "test-owner",
    repoName: "test-repo",
    repoBranch: "main",
  },
}));

const TOKEN = "ghp_test-token";

function jsonResponse(data: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(data),
  } as Response;
}

beforeEach(() => {
  vi.restoreAllMocks();
});

describe("checkPushAccess", () => {
  it("returns true for repo owner without API call", async () => {
    const mockFetch = vi.fn();
    vi.stubGlobal("fetch", mockFetch);

    expect(await checkPushAccess(TOKEN, "test-owner")).toBe(true);
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("returns true for repo owner case-insensitively", async () => {
    const mockFetch = vi.fn();
    vi.stubGlobal("fetch", mockFetch);

    expect(await checkPushAccess(TOKEN, "Test-Owner")).toBe(true);
    expect(mockFetch).not.toHaveBeenCalled();
  });

  it("returns true for admin permission", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ permission: "admin" })));

    expect(await checkPushAccess(TOKEN, "someuser")).toBe(true);
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/test-owner/test-repo/collaborators/someuser/permission",
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: `Bearer ${TOKEN}` }),
      }),
    );
  });

  it("returns true for write permission", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ permission: "write" })));

    expect(await checkPushAccess(TOKEN, "writer")).toBe(true);
  });

  it("returns false for read permission", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ permission: "read" })));

    expect(await checkPushAccess(TOKEN, "reader")).toBe(false);
  });

  it("returns false for none permission", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ permission: "none" })));

    expect(await checkPushAccess(TOKEN, "nobody")).toBe(false);
  });

  it("returns false on API error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 403)));

    expect(await checkPushAccess(TOKEN, "blocked")).toBe(false);
  });
});

describe("ensureFork", () => {
  it("creates fork and returns owner", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ owner: { login: "contributor" } })),
    );

    const result = await ensureFork(TOKEN);

    expect(result).toEqual({ owner: "contributor" });
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/test-owner/test-repo/forks",
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("throws on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 403)));

    await expect(ensureFork(TOKEN)).rejects.toThrow("Failed to create fork: 403");
  });
});

describe("listForkBranches", () => {
  it("returns branches matching prefix", async () => {
    const branches = [
      { name: "main", commit: { sha: "aaa" } },
      { name: "camera/edit/olympus/om-1", commit: { sha: "bbb" } },
      { name: "camera/new/pentax/mx", commit: { sha: "ccc" } },
      { name: "other-branch", commit: { sha: "ddd" } },
    ];
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(branches)));

    const result = await listForkBranches(TOKEN, "contributor", "camera/");

    expect(result).toEqual([
      { name: "camera/edit/olympus/om-1", commitSha: "bbb" },
      { name: "camera/new/pentax/mx", commitSha: "ccc" },
    ]);
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/contributor/test-repo/branches?per_page=100",
      expect.anything(),
    );
  });

  it("returns empty array on 404 (no fork)", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 404)));

    const result = await listForkBranches(TOKEN, "contributor", "camera/");

    expect(result).toEqual([]);
  });

  it("throws on other errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 500)));

    await expect(listForkBranches(TOKEN, "contributor", "camera/")).rejects.toThrow("Failed to list branches: 500");
  });
});

describe("syncFork", () => {
  it("calls merge-upstream endpoint", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ message: "ok" })));

    await syncFork(TOKEN, "contributor");

    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/contributor/test-repo/merge-upstream",
      expect.objectContaining({ method: "POST" }),
    );
    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.branch).toBe("main");
  });

  it("does not throw on 409 (already up to date)", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 409)));

    await expect(syncFork(TOKEN, "contributor")).resolves.toBeUndefined();
  });

  it("throws on other errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 500)));

    await expect(syncFork(TOKEN, "contributor")).rejects.toThrow("Failed to sync fork: 500");
  });
});

describe("getRefSha", () => {
  it("returns the commit SHA for a branch", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ object: { sha: "abc123" } })),
    );

    const sha = await getRefSha(TOKEN, "test-owner", "main");

    expect(sha).toBe("abc123");
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/test-owner/test-repo/git/ref/heads/main",
      expect.anything(),
    );
  });

  it("throws on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 404)));

    await expect(getRefSha(TOKEN, "test-owner", "missing")).rejects.toThrow("Failed to get ref missing: 404");
  });
});

describe("getCommitTreeSha", () => {
  it("returns the tree SHA for a commit", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ tree: { sha: "tree-sha-456" } })),
    );

    const sha = await getCommitTreeSha(TOKEN, "test-owner", "commit-sha-123");

    expect(sha).toBe("tree-sha-456");
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/test-owner/test-repo/git/commits/commit-sha-123",
      expect.anything(),
    );
  });
});

describe("createGitBlob", () => {
  it("creates a blob and returns SHA", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ sha: "blob-sha-789" })),
    );

    const sha = await createGitBlob(TOKEN, "contributor", "hello world", "utf-8");

    expect(sha).toBe("blob-sha-789");
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/contributor/test-repo/git/blobs",
      expect.objectContaining({ method: "POST" }),
    );
    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.content).toBe("hello world");
    expect(body.encoding).toBe("utf-8");
  });
});

describe("createTree", () => {
  it("creates a tree with base and entries", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ sha: "tree-sha-new" })),
    );

    const entries = [{ path: "file.txt", mode: "100644" as const, type: "blob" as const, sha: "blob-sha" }];
    const sha = await createTree(TOKEN, "contributor", "base-tree-sha", entries);

    expect(sha).toBe("tree-sha-new");
    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.base_tree).toBe("base-tree-sha");
    expect(body.tree).toEqual(entries);
  });
});

describe("createCommit", () => {
  it("creates a commit and returns SHA", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(jsonResponse({ sha: "commit-sha-new" })),
    );

    const sha = await createCommit(TOKEN, "contributor", "Add camera page", "tree-sha", "parent-sha");

    expect(sha).toBe("commit-sha-new");
    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.message).toBe("Add camera page");
    expect(body.tree).toBe("tree-sha");
    expect(body.parents).toEqual(["parent-sha"]);
  });
});

describe("createRef", () => {
  it("creates a branch ref", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ ref: "refs/heads/camera/test" })));

    await createRef(TOKEN, "contributor", "camera/test", "commit-sha");

    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.ref).toBe("refs/heads/camera/test");
    expect(body.sha).toBe("commit-sha");
  });

  it("throws on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 422)));

    await expect(createRef(TOKEN, "contributor", "bad", "sha")).rejects.toThrow("Failed to create branch bad: 422");
  });
});

describe("updateRef", () => {
  it("updates an existing branch ref", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse({ ref: "refs/heads/camera/test" })));

    await updateRef(TOKEN, "contributor", "camera/test", "new-commit-sha");

    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/contributor/test-repo/git/refs/heads/camera%2Ftest",
      expect.objectContaining({ method: "PATCH" }),
    );
    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.sha).toBe("new-commit-sha");
    expect(body.force).toBe(true);
  });

  it("throws on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 422)));

    await expect(updateRef(TOKEN, "contributor", "bad", "sha")).rejects.toThrow("Failed to update branch bad: 422");
  });
});

describe("createPullRequest", () => {
  it("creates a PR and returns number + URL", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        jsonResponse({ number: 42, html_url: "https://github.com/test-owner/test-repo/pull/42" }),
      ),
    );

    const result = await createPullRequest(TOKEN, "Add camera: Olympus OM-1", "Description", "contributor:camera/new/olympus/om-1", "main");

    expect(result).toEqual({ number: 42, html_url: "https://github.com/test-owner/test-repo/pull/42" });
    expect(fetch).toHaveBeenCalledWith(
      "https://api.github.com/repos/test-owner/test-repo/pulls",
      expect.objectContaining({ method: "POST" }),
    );
    const body = JSON.parse((fetch as ReturnType<typeof vi.fn>).mock.calls[0][1].body);
    expect(body.title).toBe("Add camera: Olympus OM-1");
    expect(body.head).toBe("contributor:camera/new/olympus/om-1");
    expect(body.base).toBe("main");
  });

  it("throws on failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(jsonResponse(null, 422)));

    await expect(
      createPullRequest(TOKEN, "title", "body", "head", "base"),
    ).rejects.toThrow("Failed to create pull request: 422");
  });
});
