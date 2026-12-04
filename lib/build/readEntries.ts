// Build-time only (Node): used by the Eleventy data files, never by the admin
import fs from "fs";
import Path from "path";

export type RawEntry = {
  // The file name without .json, used as the entry's id
  id: string;
  path: string;
  raw: unknown;
};

// Reads every {id}.json in a data directory, in a stable order
export async function readJsonEntries(dir: string): Promise<RawEntry[]> {
  const names = (await fs.promises.readdir(dir))
    .filter((name) => name.endsWith(".json"))
    .sort();

  return Promise.all(
    names.map(async (name) => {
      const path = `${dir}/${name}`;
      const raw = JSON.parse(await fs.promises.readFile(path, "utf8"));
      return { id: Path.parse(name).name, path, raw };
    }),
  );
}
