import { build } from "esbuild";
import { SEARCH_SCRIPT_URL } from "../lib/search/searchIndex.ts";

// The search script, bundled from lib/search/ for browsers
export const data = {
  eleventyExcludeFromCollections: true,
  permalink: SEARCH_SCRIPT_URL,
};

export async function render() {
  const { outputFiles } = await build({
    entryPoints: ["lib/search/main.ts"],
    bundle: true,
    minify: true,
    write: false,
    format: "iife",
    target: "es2020",
  });
  return outputFiles[0].text;
}
