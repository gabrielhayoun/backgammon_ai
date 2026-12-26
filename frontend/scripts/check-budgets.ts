// `npm run size` (make size-frontend, BG-77): fails when the build in `dist/` is over the
// size budget of `budgets.json`. Run it after `vite build`.

import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { type Budgets, measure, overBudget, readBuild } from "./budgets.ts";

const FRONTEND = resolve(import.meta.dirname, "..");
const budgets = JSON.parse(
  readFileSync(resolve(FRONTEND, "budgets.json"), "utf8"),
) as Budgets;

const { indexHtml, sizes } = readBuild(resolve(FRONTEND, "dist"));
const measured = measure(indexHtml, sizes);
const failures = overBudget(measured, budgets);

const kilobytes = (bytes: number): string => `${(bytes / 1000).toFixed(1)} kB`;
process.stdout.write(
  [
    `initial JavaScript   ${kilobytes(measured.initialJs)} of ${kilobytes(budgets.initialJs)} gzipped`,
    `largest route chunk  ${kilobytes(measured.largestRouteChunk)} of ${kilobytes(budgets.largestRouteChunk)} (${measured.largestRouteChunkFile})`,
    `CSS                  ${kilobytes(measured.css)} of ${kilobytes(budgets.css)}`,
    "",
  ].join("\n"),
);
for (const failure of failures) {
  process.stderr.write(`Over budget: ${failure}\n`);
}
process.exitCode = failures.length === 0 ? 0 : 1;
