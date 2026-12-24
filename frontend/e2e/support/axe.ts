import { AxeBuilder } from "@axe-core/playwright";
import { type Page, test } from "@playwright/test";

// How the suite runs axe (BG-17 Q013): axe's default rules (WCAG 2.0 to 2.2, A and AA,
// and best practices) plus `target-size` (WCAG 2.2's 24 px targets), which its defaults
// leave off. No rule is disabled and nothing is excluded. Text drawn in the SVG sits
// under the overlay, so axe lists its contrast as "incomplete": BG-16's contrast tests
// cover it.

type AxeResults = Awaited<ReturnType<AxeBuilder["analyze"]>>;

/** Rules axe leaves off by default that this suite turns on. */
const EXTRA_RULES = { "target-size": { enabled: true } };

/**
 * Scans the whole page with axe, and attaches axe's full results to the report.
 *
 * @param page - The page, fully rendered.
 * @returns One line per violated rule: its id, what it asks and how many elements fail
 *   it; empty when there is no violation.
 */
export async function axeViolations(page: Page): Promise<readonly string[]> {
  const results: AxeResults = await new AxeBuilder({ page })
    .options({ rules: EXTRA_RULES })
    .analyze();
  await test.info().attach("axe-results.json", {
    body: JSON.stringify(results, null, 2),
    contentType: "application/json",
  });
  return results.violations.map(
    (violation) =>
      `${violation.id}: ${violation.help} (${String(violation.nodes.length)} elements)`,
  );
}
