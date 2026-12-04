import { parseItemPage, serializeItemPage } from "@shared/itemPage";
import type { CameraPage } from "@shared/types/cameraPage";
import { config } from "../config";
import {
  API_BASE,
  headers,
  repoUrl,
  decodeBase64Utf8,
  type GitHubContentItem,
  type GitHubFileContent,
  listForkBranches,
  commitToBranch,
  type FileChange,
  type SaveToForkBranchResult,
  type ForkBranch,
} from "./github";

const CAMERAS_PATH = "site/cameras";
const FILES_PATH = "site/files";
const LINKS_PATH = "site/_data/links";

export interface CameraFileEntry {
  manufacturer: string;
  manufacturerSlug: string;
  model: string;
  modelSlug: string;
}

export interface FetchCameraResult {
  cameraPage: CameraPage;
  sha: string;
}

export interface NewLinkEntry {
  id: string;
  title: string;
  url: string;
  description: string;
  thumbnailBlob: Blob;
}

export async function listCameraFiles(
  token: string,
): Promise<CameraFileEntry[]> {
  const res = await fetch(repoUrl(CAMERAS_PATH), {
    headers: headers(token),
  });

  if (!res.ok) {
    throw new Error(`Failed to list cameras: ${res.status}`);
  }

  const items: GitHubContentItem[] = await res.json();
  const manufacturers = items.filter(
    (item) => item.type === "dir",
  );

  const cameras: CameraFileEntry[] = [];

  for (const mfg of manufacturers) {
    const mfgRes = await fetch(repoUrl(`${CAMERAS_PATH}/${mfg.name}`), {
      headers: headers(token),
    });

    if (!mfgRes.ok) continue;

    const mfgItems: GitHubContentItem[] = await mfgRes.json();
    for (const item of mfgItems) {
      if (item.type === "file" && item.name.endsWith(".md") && item.name !== "index.md") {
        const modelSlug = item.name.replace(/\.md$/, "");
        cameras.push({
          manufacturer: mfg.name,
          manufacturerSlug: mfg.name,
          model: modelSlug,
          modelSlug,
        });
      }
    }
  }

  return cameras;
}

async function fetchAndParseCameraPage(
  url: string,
  token: string,
): Promise<FetchCameraResult> {
  const res = await fetch(url, { headers: headers(token) });

  if (!res.ok) {
    throw new Error(`Failed to fetch camera page: ${res.status}`);
  }

  const file: GitHubFileContent = await res.json();
  return { cameraPage: parseItemPage(decodeBase64Utf8(file.content)), sha: file.sha };
}

export async function fetchCameraPage(
  token: string,
  manufacturerSlug: string,
  modelSlug: string,
): Promise<FetchCameraResult> {
  const url = repoUrl(`${CAMERAS_PATH}/${manufacturerSlug}/${modelSlug}.md`);
  return fetchAndParseCameraPage(url, token);
}

export async function fetchCameraPageFromRef(
  token: string,
  owner: string,
  branch: string,
  manufacturerSlug: string,
  modelSlug: string,
): Promise<FetchCameraResult> {
  const url = `${API_BASE}/repos/${owner}/${config.repoName}/contents/${CAMERAS_PATH}/${manufacturerSlug}/${modelSlug}.md?ref=${encodeURIComponent(branch)}`;
  return fetchAndParseCameraPage(url, token);
}

export async function listPdfFiles(token: string): Promise<string[]> {
  const res = await fetch(repoUrl(FILES_PATH), {
    headers: headers(token),
  });

  if (!res.ok) {
    throw new Error(`Failed to list PDF files: ${res.status}`);
  }

  const items: GitHubContentItem[] = await res.json();
  return items
    .filter((item) => item.type === "file" && item.name.endsWith(".pdf"))
    .map((item) => item.name.replace(/\.pdf$/, ""));
}

export async function listExistingLinks(token: string): Promise<string[]> {
  const res = await fetch(repoUrl(LINKS_PATH), {
    headers: headers(token),
  });

  if (res.status === 404) return [];

  if (!res.ok) {
    throw new Error(`Failed to list links: ${res.status}`);
  }

  const items: GitHubContentItem[] = await res.json();
  return items
    .filter((item) => item.type === "file" && item.name.endsWith(".json"))
    .map((item) => item.name.replace(/\.json$/, ""));
}

export async function listCameraBranches(
  token: string,
  username: string,
): Promise<ForkBranch[]> {
  return listForkBranches(token, username, "camera/");
}

export interface CameraChanges {
  manufacturerSlug: string;
  modelSlug: string;
  cameraPage: CameraPage;
  newLinks: NewLinkEntry[];
  // A manufacturer without an index page yet gets one
  isNewManufacturer: boolean;
}

// Every file a camera page save writes
export function cameraPageChanges({
  manufacturerSlug,
  modelSlug,
  cameraPage,
  newLinks,
  isNewManufacturer,
}: CameraChanges): FileChange[] {
  const changes: FileChange[] = [
    {
      path: `${CAMERAS_PATH}/${manufacturerSlug}/${modelSlug}.md`,
      text: serializeItemPage(cameraPage, "cameras"),
    },
  ];

  if (isNewManufacturer) {
    changes.push({
      path: `${CAMERAS_PATH}/${manufacturerSlug}/index.md`,
      text: `---\ntags: manufacturers\nlayout: manufacturerIndex.11ty.tsx\nmanufacturer: ${cameraPage.manufacturer}\n---\n`,
    });
  }

  for (const link of newLinks) {
    const { title, url, description } = link;
    changes.push(
      {
        path: `${LINKS_PATH}/${link.id}.json`,
        text: JSON.stringify({ title, url, description }, null, 2) + "\n",
      },
      { path: `${LINKS_PATH}/${link.id}.jpg`, binary: link.thumbnailBlob },
    );
  }

  return changes;
}

export interface SaveCameraRequest extends Omit<CameraChanges, "isNewManufacturer"> {
  existingForkOwner: string | null;
  existingBranchName: string | null;
  newBranchName: string;
  existingManufacturers: string[];
  onProgress: (step: string) => void;
}

export async function saveCameraToForkBranch(
  token: string,
  username: string,
  {
    manufacturerSlug,
    modelSlug,
    cameraPage,
    newLinks,
    existingManufacturers,
    existingForkOwner,
    existingBranchName,
    newBranchName,
    onProgress,
  }: SaveCameraRequest,
): Promise<SaveToForkBranchResult> {
  const name = `${cameraPage.manufacturer} ${cameraPage.model}`;

  return commitToBranch(token, username, {
    existingForkOwner,
    existingBranchName,
    newBranchName,
    changes: cameraPageChanges({
      manufacturerSlug,
      modelSlug,
      cameraPage,
      newLinks,
      isNewManufacturer: !existingManufacturers.includes(manufacturerSlug),
    }),
    message: existingBranchName ? `Update camera: ${name}` : `Add camera: ${name}`,
    onProgress,
  });
}
