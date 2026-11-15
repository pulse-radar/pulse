import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

/** Stamps the deployed commit into index.html so production can be traced to a build. */
function buildStamp(): Plugin {
  const sha = (process.env.WORKERS_CI_COMMIT_SHA || process.env.CF_PAGES_COMMIT_SHA || "local").slice(0, 7);
  return {
    name: "pulse-build-stamp",
    transformIndexHtml: () => [{ tag: "meta", attrs: { name: "pulse-build", content: sha }, injectTo: "head" }],
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), buildStamp()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    host: true,
  },
});

