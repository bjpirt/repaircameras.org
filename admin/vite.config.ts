import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { existsSync, readFileSync } from "fs";
import { resolve } from "path";

// The site build publishes /admin/content-index.json alongside the admin. In
// development, serve the copy from the last local site build instead.
function devContentIndex(): Plugin {
  const indexPath = resolve(__dirname, "../_site/admin/content-index.json");
  return {
    name: "dev-content-index",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use("/admin/content-index.json", (_req, res) => {
        if (!existsSync(indexPath)) {
          res.statusCode = 404;
          res.end("Build the site first (npm run build) to generate the content index");
          return;
        }
        res.setHeader("Content-Type", "application/json");
        res.end(readFileSync(indexPath));
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), devContentIndex()],
  base: "/admin/",
  build: {
    outDir: "../site/admin",
    emptyOutDir: true,
  },
  resolve: {
    alias: {
      "@shared": resolve(__dirname, "../lib"),
    },
  },
});
