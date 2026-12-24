/**
 * axe in component tests (BG-45, spec Q012): runs axe-core on a rendered tree in jsdom, with
 * the rules jsdom can judge. jsdom has no layout or painted colours, so the rules that
 * need them (contrast, target size) are left to the browser run (`e2e/support/axe.ts`
 * for the playground, and the manual run of each ticket); every other rule is on.
 */

import axe from "axe-core";
import { vi } from "vitest";

/** The rules that need a browser's layout and painting. */
const NEEDS_A_BROWSER = ["color-contrast", "target-size"];

/** axe asks jsdom for a canvas, which it does not implement and says so; none is needed. */
async function withoutCanvas<T>(run: () => Promise<T>): Promise<T> {
  const spy = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  try {
    return await run();
  } finally {
    spy.mockRestore();
  }
}

/**
 * Scans a rendered tree with axe.
 *
 * @param container - The element to scan, in the document.
 * @returns One line per violated rule: its id, what it asks and how many elements fail
 *   it; empty when there is no violation.
 */
export async function axeViolations(container: Element): Promise<readonly string[]> {
  const rules = Object.fromEntries(
    NEEDS_A_BROWSER.map((id) => [id, { enabled: false }] as const),
  );
  const results = await withoutCanvas(() => axe.run(container, { rules }));
  return results.violations.map(
    (violation) =>
      `${violation.id}: ${violation.help} (${String(violation.nodes.length)} elements)`,
  );
}
