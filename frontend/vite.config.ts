/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// VITE_BASE is set only for the GitHub Pages build (served from a sub-path).
export default defineConfig({
  base:
    (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.VITE_BASE ?? "/",
  plugins: [react()],
  worker: { format: "es" },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    globals: true,
  },
});
