import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  // In production one web server serves both, so the browser always talks to its own origin.
  server: { port: 5173, strictPort: true, proxy: { "/api": "http://localhost:8080" } },
  test: {
    environment: "jsdom",
    setupFiles: "src/test/setup.ts",
    unstubGlobals: true,
    css: { include: /index\.css/ },
  },
});
