import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import eslintConfigPrettier from "eslint-config-prettier/flat";
import boundaries from "eslint-plugin-boundaries";
import jsxA11y from "eslint-plugin-jsx-a11y";
import reactHooks from "eslint-plugin-react-hooks";
import { reactRefresh } from "eslint-plugin-react-refresh";
import tseslint from "typescript-eslint";

export default defineConfig(
  globalIgnores(["dist", "coverage", "src/shared/api/generated"]),

  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  tseslint.configs.stylisticTypeChecked,
  {
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      "@typescript-eslint/switch-exhaustiveness-check": "error",
    },
  },
  {
    // Plain JS config files belong to no TypeScript project.
    files: ["**/*.js"],
    extends: [tseslint.configs.disableTypeChecked],
  },

  {
    files: ["src/**/*.{ts,tsx}"],
    extends: [
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite(),
      jsxA11y.flatConfigs.strict,
    ],
    rules: {
      // Named exports only (TY201). Config files outside src keep their default exports.
      "no-restricted-exports": [
        "error",
        {
          restrictDefaultExports: {
            direct: true,
            named: true,
            defaultFrom: true,
            namedFrom: true,
            namespaceFrom: true,
          },
        },
      ],
    },
  },

  {
    // Layering (TY204): imports flow app -> features -> shared -> domain.
    files: ["src/**/*.{ts,tsx}"],
    plugins: { boundaries },
    extends: [boundaries.configs.strict],
    settings: {
      "boundaries/root-path": import.meta.dirname,
      "import/resolver": {
        node: { extensions: [".ts", ".tsx", ".js", ".jsx"] },
      },
      "boundaries/elements": [
        { type: "app", pattern: "src/app", partialMatch: false },
        {
          type: "features",
          pattern: "src/features/*",
          capture: ["feature"],
          partialMatch: false,
        },
        { type: "shared", pattern: "src/shared", partialMatch: false },
        { type: "domain", pattern: "src/domain", partialMatch: false },
        { type: "styles", pattern: "src/styles", partialMatch: false },
        { type: "test", pattern: "src/test", partialMatch: false },
      ],
      "boundaries/files": [
        // Element patterns match folders, so the entry file is classified on its own.
        { category: "entry", pattern: "src/main.tsx" },
        { category: "test", pattern: "src/**/*.test.{ts,tsx}" },
      ],
    },
    rules: {
      "boundaries/dependencies": [
        "error",
        {
          default: "disallow",
          policies: [
            {
              // main.tsx only mounts the app and loads the global styles.
              from: { file: { categories: "entry" } },
              allow: { to: { element: { type: ["app", "styles"] } } },
            },
            {
              from: { element: { type: "app" } },
              allow: { to: { element: { type: ["shared", "domain", "styles"] } } },
            },
            {
              // A feature is imported only through its index.ts.
              from: { element: { type: ["app", "test"] } },
              allow: {
                to: { element: { type: "features", fileInternalPath: "index.ts" } },
              },
            },
            {
              from: { element: { type: "features" } },
              allow: { to: { element: { type: ["shared", "domain", "styles"] } } },
            },
            {
              from: { element: { type: "shared" } },
              allow: { to: { element: { type: "domain" } } },
            },
            // domain and styles import nothing from src.
            {
              // Test utilities may reach every layer...
              from: { element: { type: "test" } },
              allow: {
                to: { element: { type: ["app", "shared", "domain", "styles"] } },
              },
            },
            {
              // ...and only test files may import them.
              from: { file: { categories: "test" } },
              allow: { to: { element: { type: "test" } } },
            },
          ],
        },
      ],
    },
  },

  eslintConfigPrettier,
);
