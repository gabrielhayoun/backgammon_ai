import babel from "@rolldown/plugin-babel";
import tailwindcss from "@tailwindcss/vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// https://vite.dev/config/ and https://vitest.dev/config/
export default defineConfig({
  // Tailwind v4 compiles src/styles/global.css (ADR-008). plugin-react v6 has no `babel`
  // option: React Compiler runs through @rolldown/plugin-babel with the preset that
  // plugin-react exports.
  plugins: [tailwindcss(), react(), babel({ presets: [reactCompilerPreset()] })],
  server: {
    port: 3000,
    strictPort: true,
  },
  preview: {
    port: 3000,
    strictPort: true,
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
    // Vitest blanks CSS by default; the theme mapping test reads theme.css as text.
    css: { include: [/src\/styles\/theme\.css/] },
    coverage: {
      provider: "v8",
      include: ["src/**/*.{ts,tsx}"],
      exclude: ["src/**/*.test.{ts,tsx}", "src/test/**", "src/main.tsx"],
      // Gates from AGENTS.md, enforced by `npm run test:coverage` (plain `npm run test`
      // skips coverage to stay fast). shared (90%) and features (80%) join with their code.
      thresholds: {
        "src/domain/**": { lines: 95, branches: 95, functions: 95, statements: 95 },
      },
    },
  },
});
