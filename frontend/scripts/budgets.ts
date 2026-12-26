// The size budget of the production build (BG-77): the gzipped JavaScript a page needs
// before it can start (the entry script and the chunks `index.html` preloads), the largest
// chunk a route loads on demand, and the CSS. `budgets.json` holds the limits, from a
// measured build with a margin; `check-budgets.ts` runs this after `vite build`.

import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

/** The limits, in gzipped bytes, that the build must stay under. */
export interface Budgets {
  /** The entry script and every chunk `index.html` loads or preloads. */
  readonly initialJs: number;
  /** The largest JavaScript chunk that is not part of the initial load. */
  readonly largestRouteChunk: number;
  /** Every stylesheet of the build. */
  readonly css: number;
}

/** What a build weighs, in the same terms. */
export interface Measured extends Budgets {
  /** The file of the largest route chunk, for the message that names it. */
  readonly largestRouteChunkFile: string;
}

/** The gzipped size of each file of the build's `assets/` folder, by its path from the build. */
export type AssetSizes = Readonly<Record<string, number>>;

/** The files `index.html` loads at once: its scripts and preloaded modules, and its styles. */
export interface InitialAssets {
  readonly scripts: readonly string[];
  readonly styles: readonly string[];
}

function attributeOf(tag: string, name: string): string | undefined {
  return new RegExp(`\\s${name}="([^"]*)"`).exec(tag)?.[1];
}

/** `/assets/x.js` and `assets/x.js` name the same file of the build. */
function withoutSlash(path: string): string {
  return path.replace(/^\//, "");
}

/**
 * Reads which files the page loads before anything else runs.
 *
 * @param indexHtml - The build's `index.html`.
 * @returns The scripts (the module script and the modules it preloads) and the stylesheets.
 */
export function initialAssets(indexHtml: string): InitialAssets {
  const scripts: string[] = [];
  const styles: string[] = [];
  for (const [tag] of indexHtml.matchAll(/<(?:script|link)\b[^>]*>/g)) {
    const source = attributeOf(tag, "src") ?? attributeOf(tag, "href");
    if (source === undefined) {
      continue;
    }
    if (tag.startsWith("<script") && attributeOf(tag, "type") === "module") {
      scripts.push(withoutSlash(source));
    } else if (attributeOf(tag, "rel") === "modulepreload") {
      scripts.push(withoutSlash(source));
    } else if (attributeOf(tag, "rel") === "stylesheet") {
      styles.push(withoutSlash(source));
    }
  }
  return { scripts, styles };
}

/**
 * Weighs a build against the terms of the budget.
 *
 * @param indexHtml - The build's `index.html`.
 * @param sizes - The gzipped size of every `.js` and `.css` file of the build.
 * @returns What the initial load, the largest route chunk and the CSS weigh.
 * @throws Error when `index.html` names a file the build does not hold.
 */
export function measure(indexHtml: string, sizes: AssetSizes): Measured {
  const initial = initialAssets(indexHtml);
  for (const file of [...initial.scripts, ...initial.styles]) {
    if (!(file in sizes)) {
      throw new Error(`index.html loads ${file}, which the build does not hold.`);
    }
  }
  const at = (file: string): number => sizes[file] ?? 0;
  const javascript = Object.keys(sizes).filter((file) => file.endsWith(".js"));
  const lazy = javascript.filter((file) => !initial.scripts.includes(file));
  const largest = lazy.reduce<string>(
    (best, file) => (best === "" || at(file) > at(best) ? file : best),
    "",
  );
  return {
    initialJs: initial.scripts.reduce((sum, file) => sum + at(file), 0),
    largestRouteChunk: at(largest),
    largestRouteChunkFile: largest,
    css: Object.keys(sizes)
      .filter((file) => file.endsWith(".css"))
      .reduce((sum, file) => sum + at(file), 0),
  };
}

/**
 * The limits a build passes.
 *
 * @param measured - What the build weighs.
 * @param budgets - The limits.
 * @returns One sentence for each limit that the build is over; empty when it is within all.
 */
export function overBudget(measured: Measured, budgets: Budgets): readonly string[] {
  const rows: readonly [string, number, number][] = [
    ["initial JavaScript", measured.initialJs, budgets.initialJs],
    [
      `largest route chunk (${measured.largestRouteChunkFile})`,
      measured.largestRouteChunk,
      budgets.largestRouteChunk,
    ],
    ["CSS", measured.css, budgets.css],
  ];
  return rows
    .filter(([, size, limit]) => size > limit)
    .map(
      ([name, size, limit]) =>
        `${name} is ${String(size)} bytes gzipped, ${String(size - limit)} over its budget of ${String(limit)}`,
    );
}

/**
 * The sizes of a build's files, as `vite build` leaves them.
 *
 * @param directory - The build (`dist`).
 * @returns Its `index.html` and the gzipped size of each script and stylesheet.
 */
export function readBuild(directory: string): {
  readonly indexHtml: string;
  readonly sizes: AssetSizes;
} {
  const sizes: Record<string, number> = {};
  const folder = join(directory, "assets");
  for (const name of readdirSync(folder)) {
    if (name.endsWith(".js") || name.endsWith(".css")) {
      sizes[`assets/${name}`] = gzipSync(readFileSync(join(folder, name)), {
        level: 9,
      }).length;
    }
  }
  return { indexHtml: readFileSync(join(directory, "index.html"), "utf8"), sizes };
}
