import "tsx/esm";
import { jsxToString } from "jsx-async-runtime";
import * as sass from "sass";
import { resolve } from "path";

export async function eleventySetup(eleventyConfig) {
  // Imported here, not above: TypeScript only loads once tsx/esm has run
  const { isBeta } = await import("./lib/build/siteEnv.ts");
  const { COVERS_DIR, COVERS_URL } = await import("./lib/covers.ts");

  eleventyConfig.addExtension(["11ty.jsx", "11ty.ts", "11ty.tsx"], {
    key: "11ty.js",
    compile: function () {
      return async function (data) {
        const content = await this.defaultRenderer(data);
        const result = await jsxToString(content);
        return `<!doctype html>\n${result}`;
      };
    },
  });

  eleventyConfig.addTemplateFormats("11ty.ts,11ty.tsx");
  // `--serve` would otherwise scan JS templates and data files for their
  // imports, and its parser can't read the TypeScript they import from lib/.
  // Watch the shared code directly instead.
  eleventyConfig.setWatchJavaScriptDependencies(false);
  eleventyConfig.addWatchTarget("./components/");
  eleventyConfig.addWatchTarget("./lib/");

  // Support TypeScript data files — tsx/esm hook handles the transformation
  eleventyConfig.addDataExtension("ts", {
    read: false,
    parser: async (filePath) => {
      const mod = await import(resolve(filePath));
      return typeof mod.default === "function" ? mod.default() : mod.default;
    },
  });

  eleventyConfig.addTemplateFormats("scss");

  // Creates the extension for use
  eleventyConfig.addExtension("scss", {
    outputFileExtension: "css",

    // `compile` is called once per .scss file in the input directory
    compile: async function (inputContent) {
      let result = sass.compileString(inputContent);

      // This is the render function, `data` is the full data cascade
      return async (data) => {
        return result.css;
      };
    },
  });

  eleventyConfig.addPassthroughCopy("site/static/img/*");
  eleventyConfig.addPassthroughCopy("site/static/js/*.js");
  // Each document's first page, for its own page
  eleventyConfig.addPassthroughCopy({ [COVERS_DIR]: COVERS_URL });
  // Inter, served from here so that visitors' browsers don't ask Google for it
  const inter = "node_modules/@fontsource-variable/inter";
  eleventyConfig.addPassthroughCopy({
    [`${inter}/files/inter-latin-wght-normal.woff2`]: "static/fonts/inter-latin.woff2",
    [`${inter}/files/inter-latin-ext-wght-normal.woff2`]: "static/fonts/inter-latin-ext.woff2",
    [`${inter}/LICENSE`]: "static/fonts/LICENSE.txt",
  });
  // The admin is only on the live site, even if there's a local build of it
  if (!isBeta()) eleventyConfig.addPassthroughCopy("site/admin");

  return {
    dir: {
      input: "site",
      layouts: "../_layouts",
    },
  };
}

export default eleventySetup;
