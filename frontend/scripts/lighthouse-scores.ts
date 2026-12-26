// What `make lighthouse` does with the numbers (BG-77): the median of a page's runs, the
// budget each median must meet, and the table that says which pages miss and by how much.
// The module is pure: `lighthouse.ts` runs the browser and passes the results in.

/** The two scores a run of Lighthouse is held to, from 0 to 100. */
export interface Scores {
  readonly performance: number;
  readonly accessibility: number;
}

/** The metrics of a run that explain its performance score. */
export interface Metrics {
  /** Largest Contentful Paint, in milliseconds. */
  readonly lcp: number;
  /** Total Blocking Time, in milliseconds. */
  readonly tbt: number;
  /** Cumulative Layout Shift, unitless. */
  readonly cls: number;
}

/** What one run of Lighthouse on one page yields. */
export interface Run {
  readonly scores: Scores;
  readonly metrics: Metrics;
  /** The audits the run failed in either category, by id (empty when it failed none). */
  readonly failedAudits: readonly string[];
}

/** How a page was loaded: a phone, or a desktop (Lighthouse's own two presets). */
export type FormFactor = "mobile" | "desktop";

/** The result for one page and form factor: the median of its runs. */
export interface PageResult {
  readonly page: string;
  readonly formFactor: FormFactor;
  /** How many runs the median is of. */
  readonly runs: number;
  readonly scores: Scores;
  /** The metrics of the run whose performance is the median. */
  readonly metrics: Metrics;
  /** The audits failed by the run whose performance is the median. */
  readonly failedAudits: readonly string[];
}

/** The scores a page must reach (PRD FR-412). */
export const BUDGET: Scores = { performance: 90, accessibility: 95 };

/**
 * The median of numbers; of an even count, the mean of the two in the middle.
 *
 * @param values - At least one number.
 * @returns The median.
 * @throws RangeError when there is no number.
 */
export function median(values: readonly number[]): number {
  if (values.length === 0) {
    throw new RangeError("The median of no runs is undefined.");
  }
  const sorted = [...values].sort((left, right) => left - right);
  const middle = Math.floor(sorted.length / 2);
  const upper = sorted[middle];
  const lower = sorted[middle - 1];
  if (upper === undefined) {
    throw new RangeError("The median of no runs is undefined.");
  }
  return sorted.length % 2 === 1 || lower === undefined ? upper : (lower + upper) / 2;
}

/**
 * Reduces the runs of one page to its result: the median of each score, and the metrics
 * and failed audits of the run whose performance is the median (the lower one of an even
 * count), so that the numbers explain the score they sit beside.
 *
 * @param page - The page's name.
 * @param formFactor - How it was loaded.
 * @param runs - Its runs, at least one.
 * @returns The page's result.
 */
export function summarise(
  page: string,
  formFactor: FormFactor,
  runs: readonly Run[],
): PageResult {
  const ordered = [...runs].sort(
    (left, right) => left.scores.performance - right.scores.performance,
  );
  const representative = ordered[Math.floor((ordered.length - 1) / 2)];
  if (representative === undefined) {
    throw new RangeError("A page has no result without a run.");
  }
  return {
    page,
    formFactor,
    runs: runs.length,
    scores: {
      performance: median(runs.map((run) => run.scores.performance)),
      accessibility: median(runs.map((run) => run.scores.accessibility)),
    },
    metrics: representative.metrics,
    failedAudits: representative.failedAudits,
  };
}

/**
 * The ways a result misses the budget.
 *
 * @param result - A page's result.
 * @param budget - The scores it must reach.
 * @returns One sentence for each score under its budget; empty when the page passes.
 */
export function misses(result: PageResult, budget: Scores = BUDGET): readonly string[] {
  const found: string[] = [];
  if (result.scores.performance < budget.performance) {
    found.push(
      `performance ${String(result.scores.performance)} is under ${String(budget.performance)}`,
    );
  }
  if (result.scores.accessibility < budget.accessibility) {
    found.push(
      `accessibility ${String(result.scores.accessibility)} is under ${String(budget.accessibility)}`,
    );
  }
  return found;
}

/**
 * The results as a Markdown table, the pages with their two scores and the metrics
 * behind the performance, one row for each page and form factor.
 *
 * @param results - Every page's result.
 * @param budget - The scores each must reach, to mark a miss.
 * @returns The table.
 */
export function renderTable(
  results: readonly PageResult[],
  budget: Scores = BUDGET,
): string {
  const rows = results.map((result) => {
    return [
      result.page,
      result.formFactor,
      String(result.scores.performance),
      String(result.scores.accessibility),
      String(Math.round(result.metrics.lcp)),
      String(Math.round(result.metrics.tbt)),
      result.metrics.cls.toFixed(3),
      misses(result, budget).length > 0 ? "**miss**" : "ok",
    ].join(" | ");
  });
  return [
    "| page | form factor | performance | accessibility | LCP ms | TBT ms | CLS | budget |",
    "|---|---|---|---|---|---|---|---|",
    ...rows.map((row) => `| ${row} |`),
  ].join("\n");
}
