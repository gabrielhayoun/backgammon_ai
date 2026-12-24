import { expect, type Locator, type Page } from "@playwright/test";

/** Where the dev server serves the playground (dev/playground.html). */
export const PLAYGROUND_PATH = "/dev/playground";

/** The `fixture` value that selects the five drawing cases together. */
export const DRAWING_CASES = "drawing-cases";

/** What a playground URL selects; a parameter left out takes the page's default. */
export interface PlaygroundQuery {
  readonly fixture?: string;
  readonly preset?: string;
  readonly viewer?: string;
  readonly home?: string;
}

/**
 * Builds a playground URL, relative to the suite's base URL.
 *
 * @param query - The parameters to set, in the page's own names.
 * @returns For example `/dev/playground?fixture=bear-off&preset=midnight`.
 */
export function playgroundUrl(query: PlaygroundQuery = {}): string {
  const parameters = new URLSearchParams();
  for (const [name, value] of Object.entries(query)) {
    if (typeof value === "string") {
      parameters.set(name, value);
    }
  }
  const search = parameters.toString();
  return search === "" ? PLAYGROUND_PATH : `${PLAYGROUND_PATH}?${search}`;
}

/**
 * Names a board as the playground does (`boardLabel` in
 * src/dev/playground/playground-selection.ts).
 *
 * @param fixtureId - The board's fixture.
 * @param presetName - The display name of the preset it wears.
 * @returns `<fixture id> in <preset name>`, such as `bear-off in Midnight`.
 */
export function boardName(fixtureId: string, presetName: string): string {
  return `${fixtureId} in ${presetName}`;
}

/**
 * Finds one board by its exact name, so that `opening` never finds `opening-6-5`.
 *
 * @param page - The playground.
 * @param name - The board's name, from {@link boardName}.
 * @returns The board's group.
 */
export function boardByName(page: Page, name: string): Locator {
  return page.getByRole("group", { name, exact: true });
}

/**
 * Finds the boards of the page, in order: the groups of the board list, which its
 * heading names after their count (the selects' option groups are not in it).
 *
 * @param page - The playground.
 * @param count - How many boards the page shows.
 * @returns Every board's group.
 */
export function boardsOnPage(page: Page, count: number): Locator {
  const heading = count === 1 ? "1 board" : `${String(count)} boards`;
  return page.getByRole("list", { name: heading, exact: true }).getByRole("group");
}

/**
 * Checks that the page shows exactly these boards, in this order, by their accessible
 * names. It asserts board by board: in Playwright's Firefox, `evaluateAll` on a locator
 * found by role crashes the page.
 *
 * @param page - The playground.
 * @param names - The boards' names, in page order.
 */
export async function expectBoards(
  page: Page,
  names: readonly string[],
): Promise<void> {
  const boards = boardsOnPage(page, names.length);
  await expect(boards).toHaveCount(names.length);
  for (const [index, name] of names.entries()) {
    await expect(boards.nth(index)).toHaveAccessibleName(name);
  }
}
