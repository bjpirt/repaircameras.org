import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import { resolve } from "path";

export default defineConfig({
  // The site's own components are not React: their JSX is compiled as the root
  // tsconfig.json says, for jsx-async-runtime
  plugins: [react({ include: /\/admin\/src\/.*\.[jt]sx?$/ })],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test-setup.ts"],
    // lib/ is shared with the site, and components/ is the site's, but both are
    // tested here, as this is the only runner
    include: ["src/**/*.{test,spec}.{ts,tsx}", "../lib/**/*.test.ts", "../components/**/*.test.tsx"],
    exclude: ["e2e/**", "**/node_modules/**"],
  },
  server: {
    fs: {
      // lib/ lives above the admin app, which is the vite root
      allow: [resolve(__dirname, "..")],
    },
  },
  resolve: {
    alias: {
      "@shared": resolve(__dirname, "../lib"),
    },
  },
});
