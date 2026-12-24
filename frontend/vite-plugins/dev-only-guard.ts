import { resolve } from "node:path";

import type { Plugin } from "vite";

/**
 * The folders, relative to the frontend, whose code and data only the dev server may
 * serve (BG-17): the dev-only pages, the board fixtures and the shared fixture files.
 */
export const DEV_ONLY_PATHS: readonly string[] = Object.freeze([
  "src/dev",
  "src/fixtures",
  "../contracts/fixtures",
]);

/** The one HTML page a production build may emit. */
const PRODUCTION_PAGE = "index.html";

/** What the guard reads of one output file of a bundle: a chunk of code or an asset. */
export type BundleOutput =
  | {
      readonly type: "chunk";
      readonly fileName: string;
      /** The absolute ids of the modules bundled into the chunk. */
      readonly moduleIds: readonly string[];
    }
  | { readonly type: "asset"; readonly fileName: string };

// A module id may carry a virtual-module prefix (`\0`) and a query (`?import`).
function filePathOf(moduleId: string): string {
  const path = moduleId.startsWith("\0") ? moduleId.slice(1) : moduleId;
  const query = path.indexOf("?");
  return query === -1 ? path : path.slice(0, query);
}

/**
 * Lists what a production bundle holds that only the dev server may serve.
 *
 * @param outputs - The bundle's chunks and assets, in bundle order.
 * @param devOnlyRoots - Absolute paths of the dev-only folders, each ending with `/`.
 * @returns One message per dev-only module in a chunk, then per HTML page other than
 *   `index.html`, in bundle order; empty when the bundle is clean.
 */
export function findDevOnlyOutput(
  outputs: Iterable<BundleOutput>,
  devOnlyRoots: readonly string[],
): readonly string[] {
  const isDevOnly = (moduleId: string) => {
    const path = filePathOf(moduleId);
    return devOnlyRoots.some((root) => path.startsWith(root));
  };
  return [...outputs].flatMap((output) => {
    if (output.type === "asset") {
      return output.fileName.endsWith(".html") && output.fileName !== PRODUCTION_PAGE
        ? [`${output.fileName} is an HTML page other than ${PRODUCTION_PAGE}`]
        : [];
    }
    return output.moduleIds
      .filter(isDevOnly)
      .map((moduleId) => `${output.fileName} holds ${moduleId}`);
  });
}

/**
 * A build-only Vite plugin that fails the production build when the bundle holds a module
 * of a dev-only folder ({@link DEV_ONLY_PATHS}), or an HTML page other than `index.html`:
 * the proof that the dev playground and the fixtures stay out of production (BG-17 Q003).
 *
 * @returns The plugin, for `vite.config.ts`.
 */
export function devOnlyGuard(): Plugin {
  let devOnlyRoots: readonly string[] = [];
  return {
    name: "backgammon:dev-only-guard",
    apply: "build",
    configResolved(config) {
      devOnlyRoots = DEV_ONLY_PATHS.map((path) => `${resolve(config.root, path)}/`);
    },
    generateBundle(_options, bundle) {
      const problems = findDevOnlyOutput(Object.values(bundle), devOnlyRoots);
      if (problems.length > 0) {
        this.error(
          [
            "The production build holds dev-only code (BG-17):",
            ...problems.map((problem) => `  - ${problem}`),
          ].join("\n"),
        );
      }
    },
  };
}
