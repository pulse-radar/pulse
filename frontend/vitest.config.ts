import { defineConfig, mergeConfig } from "vitest/config";

import viteConfig from "./vite.config";

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      // Interaction-heavy tests (many userEvent.type calls) get close to 5s on a busy machine/CI.
      testTimeout: 15000,
      include: ["src/**/*.test.{ts,tsx}"],
      css: false,
    },
  }),
);
