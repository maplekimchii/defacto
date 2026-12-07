import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The side panel is the only bundled page; manifest, service worker and content
// scripts live in public/ and are copied to dist/ unchanged. Load dist/ unpacked.
export default defineConfig({
  plugins: [react()],
  base: "./",
  build: { outDir: "dist", emptyOutDir: true, rollupOptions: { input: "sidepanel.html" } },
});
