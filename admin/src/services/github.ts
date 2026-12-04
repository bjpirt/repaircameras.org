import { config } from "../config";

export const API_BASE = "https://api.github.com";

export interface GitHubContentItem {
  name: string;
  path: string;
  sha: string;
  type: "file" | "dir";
}

export interface GitHubFileContent {
  content: string;
  encoding: "base64";
  sha: string;
}

export function headers(token: string) {
  return {
    Authorization: `Bearer ${token}`,
    Accept: "application/vnd.github.v3+json",
  };
}

export function repoUrl(path: string): string {
  const base = `${API_BASE}/repos/${config.repoOwner}/${config.repoName}/contents/${path}`;
  return `${base}?ref=${encodeURIComponent(config.repoBranch)}`;
}

export function decodeBase64Utf8(base64: string): string {
  const binary = atob(base64.replace(/\n/g, ""));
  const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

export function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = reader.result as string;
      resolve(dataUrl.split(",")[1]);
    };
    reader.onerror = () => reject(new Error("Failed to read blob"));
    reader.readAsDataURL(blob);
  });
}

// --- Permission check ---

const isRepoOwner = (username: string) =>
  username.toLowerCase() === config.repoOwner.toLowerCase();

export async function checkPushAccess(
  token: string,
  username: string,
): Promise<boolean> {
  // Repo owner always has push access
  if (isRepoOwner(username)) return true;

  const res = await fetch(
    `${API_BASE}/repos/${config.repoOwner}/${config.repoName}/collaborators/${encodeURIComponent(username)}/permission`,
    { headers: headers(token) },
  );

  if (!res.ok) return false;

  const data: { permission: string } = await res.json();
  return data.permission === "admin" || data.permission === "write";
}

// --- Fork & PR workflow ---

function repoApiUrl(owner: string, repo: string, path: string): string {
  return `${API_BASE}/repos/${owner}/${repo}/${path}`;
}

export async function ensureFork(
  token: string,
): Promise<{ owner: string }> {
  const res = await fetch(
    `${API_BASE}/repos/${config.repoOwner}/${config.repoName}/forks`,
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ default_branch_only: true }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to create fork: ${res.status}`);
  }

  const data: { owner: { login: string } } = await res.json();
  return { owner: data.owner.login };
}

export interface ForkBranch {
  name: string;
  commitSha: string;
}

export async function listForkBranches(
  token: string,
  forkOwner: string,
  prefix: string,
): Promise<ForkBranch[]> {
  const res = await fetch(
    repoApiUrl(forkOwner, config.repoName, "branches?per_page=100"),
    { headers: headers(token) },
  );

  // No fork exists
  if (res.status === 404) return [];

  if (!res.ok) {
    throw new Error(`Failed to list branches: ${res.status}`);
  }

  const branches: Array<{ name: string; commit: { sha: string } }> = await res.json();

  return branches
    .filter((b) => b.name.startsWith(prefix))
    .map((b) => ({ name: b.name, commitSha: b.commit.sha }));
}

export async function syncFork(
  token: string,
  forkOwner: string,
): Promise<void> {
  const res = await fetch(
    repoApiUrl(forkOwner, config.repoName, "merge-upstream"),
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ branch: config.repoBranch }),
    },
  );

  // 409 means already up to date — not an error
  if (!res.ok && res.status !== 409) {
    throw new Error(`Failed to sync fork: ${res.status}`);
  }
}

export async function getRefSha(
  token: string,
  owner: string,
  branch: string,
): Promise<string> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, `git/ref/heads/${encodeURIComponent(branch)}`),
    { headers: headers(token) },
  );

  if (!res.ok) {
    throw new Error(`Failed to get ref ${branch}: ${res.status}`);
  }

  const data: { object: { sha: string } } = await res.json();
  return data.object.sha;
}

export async function getCommitTreeSha(
  token: string,
  owner: string,
  commitSha: string,
): Promise<string> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, `git/commits/${commitSha}`),
    { headers: headers(token) },
  );

  if (!res.ok) {
    throw new Error(`Failed to get commit ${commitSha}: ${res.status}`);
  }

  const data: { tree: { sha: string } } = await res.json();
  return data.tree.sha;
}

export async function createGitBlob(
  token: string,
  owner: string,
  content: string,
  encoding: "utf-8" | "base64",
): Promise<string> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, "git/blobs"),
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ content, encoding }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to create blob: ${res.status}`);
  }

  const data: { sha: string } = await res.json();
  return data.sha;
}

export interface TreeEntry {
  path: string;
  mode: "100644";
  type: "blob";
  sha: string;
}

export async function createTree(
  token: string,
  owner: string,
  baseTreeSha: string,
  entries: TreeEntry[],
): Promise<string> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, "git/trees"),
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ base_tree: baseTreeSha, tree: entries }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to create tree: ${res.status}`);
  }

  const data: { sha: string } = await res.json();
  return data.sha;
}

export async function createCommit(
  token: string,
  owner: string,
  message: string,
  treeSha: string,
  parentSha: string,
): Promise<string> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, "git/commits"),
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ message, tree: treeSha, parents: [parentSha] }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to create commit: ${res.status}`);
  }

  const data: { sha: string } = await res.json();
  return data.sha;
}

export async function createRef(
  token: string,
  owner: string,
  branch: string,
  sha: string,
): Promise<void> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, "git/refs"),
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ ref: `refs/heads/${branch}`, sha }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to create branch ${branch}: ${res.status}`);
  }
}

export async function updateRef(
  token: string,
  owner: string,
  branch: string,
  sha: string,
): Promise<void> {
  const res = await fetch(
    repoApiUrl(owner, config.repoName, `git/refs/heads/${encodeURIComponent(branch)}`),
    {
      method: "PATCH",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ sha, force: true }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to update branch ${branch}: ${res.status}`);
  }
}

export interface PullRequestResult {
  number: number;
  html_url: string;
}

export async function createPullRequest(
  token: string,
  title: string,
  body: string,
  head: string,
  base: string,
): Promise<PullRequestResult> {
  const res = await fetch(
    `${API_BASE}/repos/${config.repoOwner}/${config.repoName}/pulls`,
    {
      method: "POST",
      headers: { ...headers(token), "Content-Type": "application/json" },
      body: JSON.stringify({ title, body, head, base }),
    },
  );

  if (!res.ok) {
    throw new Error(`Failed to create pull request: ${res.status}`);
  }

  const data: { number: number; html_url: string } = await res.json();
  return { number: data.number, html_url: data.html_url };
}

// --- Committing changes ---

// A file to write in a commit: text such as markdown or JSON, or binary data
// such as a thumbnail image
export type FileChange =
  | { path: string; text: string }
  | { path: string; binary: Blob };

// Where a save landed, so the next save can add to the same branch
export interface SaveToForkBranchResult {
  forkOwner: string;
  branchName: string;
}

export interface CommitRequest {
  // The fork and branch from an earlier save, or null for the first save
  existingForkOwner: string | null;
  existingBranchName: string | null;
  // The branch to create on the first save
  newBranchName: string;
  changes: FileChange[];
  message: string;
  onProgress: (step: string) => void;
}

// Contributors work on a fork; the repo owner branches on the repo itself
async function resolveForkOwner(
  token: string,
  username: string,
  existingForkOwner: string | null,
  onProgress: (step: string) => void,
): Promise<string> {
  if (existingForkOwner) return existingForkOwner;
  if (isRepoOwner(username)) return config.repoOwner;

  onProgress("Creating fork...");
  return (await ensureFork(token)).owner;
}

async function uploadChanges(
  token: string,
  owner: string,
  changes: FileChange[],
): Promise<TreeEntry[]> {
  const entries: TreeEntry[] = [];
  for (const change of changes) {
    const sha =
      "text" in change
        ? await createGitBlob(token, owner, change.text, "utf-8")
        : await createGitBlob(token, owner, await blobToBase64(change.binary), "base64");
    entries.push({ path: change.path, mode: "100644", type: "blob", sha });
  }
  return entries;
}

// Commits a set of file changes in one commit. The first save creates a
// branch from the latest upstream commit; later saves add to that branch.
export async function commitToBranch(
  token: string,
  username: string,
  request: CommitRequest,
): Promise<SaveToForkBranchResult> {
  const { existingBranchName, newBranchName, changes, message, onProgress } = request;
  const forkOwner = await resolveForkOwner(token, username, request.existingForkOwner, onProgress);

  onProgress("Uploading files...");
  const treeEntries = await uploadChanges(token, forkOwner, changes);

  if (existingBranchName) {
    onProgress("Creating commit...");
    const parentSha = await getRefSha(token, forkOwner, existingBranchName);
    const baseTreeSha = await getCommitTreeSha(token, forkOwner, parentSha);
    const treeSha = await createTree(token, forkOwner, baseTreeSha, treeEntries);
    const commitSha = await createCommit(token, forkOwner, message, treeSha, parentSha);
    await updateRef(token, forkOwner, existingBranchName, commitSha);
    return { forkOwner, branchName: existingBranchName };
  }

  if (!isRepoOwner(username)) {
    onProgress("Syncing fork...");
    await syncFork(token, forkOwner);
  }

  onProgress("Creating commit...");
  const parentSha = await getRefSha(token, config.repoOwner, config.repoBranch);
  const baseTreeSha = await getCommitTreeSha(token, config.repoOwner, parentSha);
  const treeSha = await createTree(token, forkOwner, baseTreeSha, treeEntries);
  const commitSha = await createCommit(token, forkOwner, message, treeSha, parentSha);
  await createRef(token, forkOwner, newBranchName, commitSha);
  return { forkOwner, branchName: newBranchName };
}
