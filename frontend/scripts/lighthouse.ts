// `make lighthouse` (BG-77, FR-412): Lighthouse on the production build, in a phone and a
// desktop profile, on every main page of the app, the median of three runs each, failing
// under 90 for performance or under 95 for accessibility.
//
// What it does, in order:
//   1. starts the app's own server over the build (`BG_STATIC_DIR`), in memory, with no
//      paid model and a short arena pace, on its own port (`LH_PORT`, 8177 by default);
//   2. seeds it as a guest does, in a browser: a finished match (for the history and the
//      replay with its chart), a match in progress (the game room) and an exhibition
//      between two built-in bots, which the arena lists and the watch page follows;
//   3. runs Lighthouse (the pinned dev dependency, simulated throttling as it ships) on
//      each page, as that guest, one run at a time;
//   4. writes the runs and a summary into `lighthouse-reports/` (git-ignored), prints
//      the table and stops the server.
// It is one process after the other on purpose: Lighthouse is CPU-bound and a second
// browser would change its numbers. Settings (all optional): `LH_PORT`, `LH_RUNS` (3),
// `LH_PAGES` (names, separated by commas; all by default), `LH_FORM_FACTORS` (`mobile`,
// `desktop` or both), `LH_NO_FAIL=1` (report, and exit 0 whatever the scores).

import { spawnSync } from "node:child_process";
import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { cpus, loadavg } from "node:os";
import { resolve } from "node:path";

import { chromium } from "@playwright/test";

import { startServer, stopServer, untilAnswers } from "./app-server.ts";
import {
  BUDGET,
  type FormFactor,
  misses,
  type PageResult,
  renderTable,
  type Run,
  summarise,
} from "./lighthouse-scores.ts";

const FRONTEND = resolve(import.meta.dirname, "..");
const REPORTS = resolve(FRONTEND, "lighthouse-reports");

const PORT = process.env.LH_PORT ?? "8177";
const ORIGIN = `http://localhost:${PORT}`;
const RUNS = Number(process.env.LH_RUNS ?? "3");

/** The addresses of the pages that need something seeded. */
interface Seed {
  readonly cookie: string;
  readonly roomId: string;
  readonly replayId: string;
  readonly watchId: string;
}

/** A main page: its name, and its path once the seed is known. */
interface Target {
  readonly name: string;
  readonly path: (seed: Seed) => string;
}

const TARGETS: readonly Target[] = [
  { name: "landing", path: () => "/" },
  { name: "play", path: () => "/play" },
  { name: "game-room", path: (seed) => `/matches/${seed.roomId}` },
  { name: "history", path: () => "/history" },
  { name: "replay", path: (seed) => `/matches/${seed.replayId}/replay` },
  { name: "arena", path: () => "/arena" },
  { name: "watch", path: (seed) => `/arena/${seed.watchId}` },
  { name: "leaderboard", path: () => "/leaderboard" },
  { name: "settings", path: () => "/settings" },
  { name: "theme-editor", path: () => "/settings/theme" },
];

function log(message: string): void {
  process.stdout.write(`${message}\n`);
}

/**
 * Seeds one guest as a person does, in a browser (`e2e/lighthouse/seed.spec.ts`), and
 * reads back what the pages need.
 */
async function seed(): Promise<Seed> {
  const file = resolve(REPORTS, "seed.json");
  const done = spawnSync(
    "npx",
    ["playwright", "test", "--config", "playwright.lighthouse.config.ts"],
    {
      cwd: FRONTEND,
      env: { ...process.env, E2E_BASE_URL: ORIGIN, LH_SEED_FILE: file },
      stdio: "inherit",
    },
  );
  if (done.status !== 0) {
    throw new Error(`Seeding failed (status ${String(done.status)}).`);
  }
  return JSON.parse(await readFile(file, "utf8")) as Seed;
}

/** One Lighthouse run's report, narrowed to the fields this script reads. */
interface Report {
  readonly categories: Record<
    string,
    { readonly score: number | null; readonly auditRefs: readonly AuditRef[] }
  >;
  readonly audits: Record<
    string,
    { readonly score: number | null; readonly numericValue?: number }
  >;
}
interface AuditRef {
  readonly id: string;
  readonly weight: number;
}

function scoreOf(report: Report, category: string): number {
  return Math.round((report.categories[category]?.score ?? 0) * 100);
}

function numeric(report: Report, audit: string): number {
  return report.audits[audit]?.numericValue ?? Number.NaN;
}

/** The audits that cost the run points: a score under 0.9 among the weighted audits. */
function failedAudits(report: Report): readonly string[] {
  const failed = new Set<string>();
  for (const category of Object.values(report.categories)) {
    for (const ref of category.auditRefs) {
      const score = report.audits[ref.id]?.score;
      if (ref.weight > 0 && score !== null && score !== undefined && score < 0.9) {
        failed.add(`${ref.id} (${score.toFixed(2)})`);
      }
    }
  }
  return [...failed];
}

/** Runs Lighthouse once; it writes `<base>.report.json` and `<base>.report.html`. */
function lighthouseOnce(
  url: string,
  formFactor: FormFactor,
  cookie: string | null,
  base: string,
): void {
  const arguments_ = [
    "lighthouse",
    url,
    "--quiet",
    "--only-categories=performance,accessibility",
    "--output=json",
    "--output=html",
    `--output-path=${base}`,
    `--chrome-flags=--headless=new`,
  ];
  if (formFactor === "desktop") {
    arguments_.push("--preset=desktop");
  }
  if (cookie !== null) {
    arguments_.push(`--extra-headers=${JSON.stringify({ Cookie: cookie })}`);
  }
  const done = spawnSync("npx", arguments_, {
    cwd: FRONTEND,
    env: { ...process.env, CHROME_PATH: chromium.executablePath() },
    stdio: ["ignore", "ignore", "inherit"],
  });
  if (done.status !== 0) {
    throw new Error(`Lighthouse failed on ${url} (status ${String(done.status)}).`);
  }
}

async function readRun(base: string): Promise<Run> {
  const report = JSON.parse(await readFile(`${base}.report.json`, "utf8")) as Report;
  return {
    scores: {
      performance: scoreOf(report, "performance"),
      accessibility: scoreOf(report, "accessibility"),
    },
    metrics: {
      lcp: numeric(report, "largest-contentful-paint"),
      tbt: numeric(report, "total-blocking-time"),
      cls: numeric(report, "cumulative-layout-shift"),
    },
    failedAudits: failedAudits(report),
  };
}

function chosen(variable: string, all: readonly string[]): readonly string[] {
  const wanted = process.env[variable];
  if (wanted === undefined || wanted === "") {
    return all;
  }
  const names = wanted.split(",").map((name) => name.trim());
  const unknown = names.filter((name) => !all.includes(name));
  if (unknown.length > 0) {
    throw new Error(
      `${variable} names unknown ${unknown.join(", ")}; known: ${all.join(", ")}`,
    );
  }
  return names;
}

function loadLine(): string {
  const [one = 0] = loadavg();
  return `load average ${one.toFixed(1)} on ${String(cpus().length)} cores`;
}

async function measure(seeded: Seed): Promise<readonly PageResult[]> {
  const targets = chosen(
    "LH_PAGES",
    TARGETS.map((target) => target.name),
  );
  const factors = chosen("LH_FORM_FACTORS", ["mobile", "desktop"]) as FormFactor[];
  const results: PageResult[] = [];
  for (const name of targets) {
    const target = TARGETS.find((candidate) => candidate.name === name);
    if (target === undefined) {
      continue;
    }
    for (const factor of factors) {
      const runs: Run[] = [];
      for (let run = 1; run <= RUNS; run += 1) {
        const base = resolve(REPORTS, `${name}-${factor}-${String(run)}`);
        lighthouseOnce(`${ORIGIN}${target.path(seeded)}`, factor, seeded.cookie, base);
        runs.push(await readRun(base));
      }
      const result = summarise(name, factor, runs);
      results.push(result);
      log(
        `${name} ${factor}: performance ${String(result.scores.performance)}, ` +
          `accessibility ${String(result.scores.accessibility)} ` +
          `(runs: ${runs.map((run) => String(run.scores.performance)).join(", ")})`,
      );
    }
  }
  return results;
}

async function main(): Promise<number> {
  await rm(REPORTS, { recursive: true, force: true });
  await mkdir(REPORTS, { recursive: true });
  log(`Lighthouse on ${ORIGIN}: ${loadLine()}`);
  const server = startServer(PORT, { BG_ARENA_PACE: "2" });
  try {
    await untilAnswers(`${ORIGIN}/api/v1/health`);
    log("The server is up; seeding a guest.");
    const seeded = await seed();
    const results = await measure(seeded);
    const table = renderTable(results);
    const missed = results.flatMap((result) =>
      misses(result).map((miss) => ({ result, miss })),
    );
    const lines = [
      `Lighthouse (median of ${String(RUNS)} runs), budget: performance ${String(BUDGET.performance)}, accessibility ${String(BUDGET.accessibility)}; ${loadLine()}`,
      "",
      table,
      "",
      ...(missed.length === 0
        ? ["Every page meets the budget."]
        : missed.map(
            ({ result, miss }) =>
              `${result.page} (${result.formFactor}): ${miss}; failed audits: ${result.failedAudits.join(", ") || "none"}`,
          )),
    ];
    await writeFile(resolve(REPORTS, "summary.md"), `${lines.join("\n")}\n`);
    await writeFile(resolve(REPORTS, "summary.json"), JSON.stringify(results, null, 2));
    log(`\n${lines.join("\n")}`);
    return missed.length > 0 && process.env.LH_NO_FAIL !== "1" ? 1 : 0;
  } finally {
    await stopServer(server);
  }
}

process.exitCode = await main();
