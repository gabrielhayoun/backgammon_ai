import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

import { devOnlyGuard } from "./vite-plugins/dev-only-guard.ts";

// https://vite.dev/config/ and https://vitest.dev/config/
export default defineConfig({
  // Tailwind v4 compiles src/styles/global.css (ADR-008). plugin-react v6 has no `babel`
  // option: React Compiler runs through @rolldown/plugin-babel with the preset that
  // plugin-react exports. devOnlyGuard fails `vite build` when the dev playground or the
  // board fixtures reach the production bundle (BG-17).
  plugins: [
    tailwindcss(),
    react(),
    babel({ presets: [reactCompilerPreset()] }),
    devOnlyGuard(),
  ],
  server: {
    port: 3000,
    strictPort: true,
    // The dev playground (dev/playground.html, BG-17) also shows the engine's goldens.
    fs: { allow: [".", "../contracts/fixtures"] },
  },
  // Both pages' dependencies are pre-bundled before the first request, so the dev server
  // never reloads a page to add one (the Playwright suite runs against it).
  optimizeDeps: { entries: ["index.html", "dev/**/*.html"] },
  preview: {
    port: 3000,
    strictPort: true,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    // Unit tests only: the Playwright specs in e2e/ run in browsers (`npm run e2e`).
    include: ["src/**/*.test.{ts,tsx}", "vite-plugins/**/*.test.ts"],
    // Vitest blanks CSS by default; the theme mapping test reads theme.css as text.
    css: { include: [/src\/styles\/theme\.css/] },
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: [
        "src/**/*.test.{ts,tsx}",
        "src/test/**",
        "src/fixtures/**",
        "src/main.tsx",
        "src/dev/**/main.tsx",
        // The generated API client (BG-25): tested through the contract, never by hand.
        "src/shared/api/generated/**",
      ],
      // Gates from AGENTS.md, enforced by `npm run test:coverage` (plain `npm run test`
      // skips coverage to stay fast). src/shared counts lines and functions only: the
      // React Compiler adds memo-cache statements and branches to components that no
      // behaviour can reach (BG-15 spec, Q010). features (80%) joins with its code.
      thresholds: {
        "src/domain/**": { lines: 95, branches: 95, functions: 95, statements: 95 },
        "src/shared/**": { lines: 90, functions: 90 },
      },
    },
  },
});
