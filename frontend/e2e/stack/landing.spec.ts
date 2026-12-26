import { expect, type Locator, type Page, test } from "@playwright/test";

import { axeViolations } from "../support/axe";

// The landing page (BG-76, FR-411, US-31): the board replays a recorded match between two
// bots, in the guest's theme, with a visible pause and play button, and the page asks the
// server for nothing. The replay is a file of the build, so the same match plays every time.
// The suite's default is reduced motion (specs wait for no animation); the specs of the
// hero's motion choose "no-preference" themselves.

const HERO_NAME = /A recorded game of backgammon between .* \(White\) and .* \(Black\)/;

/** The hero's figure, once the recording has loaded and named it. */
async function loadedHero(page: Page): Promise<Locator> {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Backgammon, against AIs that learned to play",
  );
  const figure = page.getByRole("figure", { name: HERO_NAME });
  await expect(figure).toBeVisible();
  return figure;
}

/**
 * What the hero's board says now: the name of every place and the dice, in order. The
 * board sits in an inert wrapper, which the accessibility tree leaves out, so it is read
 * from the DOM.
 */
async function boardOf(figure: Locator): Promise<string> {
  return figure
    .locator("[aria-label]")
    .evaluateAll((elements) =>
      elements.map((element) => element.getAttribute("aria-label") ?? "").join("|"),
    );
}

const pauseButton = (page: Page) =>
  page.getByRole("button", { name: "Pause the replay" });
const playButton = (page: Page) =>
  page.getByRole("button", { name: "Play the replay" });

test.describe("with motion", () => {
  test.use({ reducedMotion: "no-preference" });

  test("the hero plays the recorded match by itself", async ({ page }) => {
    const figure = await loadedHero(page);
    await expect(pauseButton(page)).toBeVisible();

    const opening = await boardOf(figure);

    await expect.poll(() => boardOf(figure), { timeout: 20_000 }).not.toBe(opening);
    // The dice have been rolled: a name of a roll is on the board.
    await expect
      .poll(() => boardOf(figure), { timeout: 20_000 })
      .toMatch(/'s dice: \d and \d/);
  });

  test("the button pauses and plays it again, from the keyboard", async ({ page }) => {
    const figure = await loadedHero(page);
    const opening = await boardOf(figure);
    await expect.poll(() => boardOf(figure), { timeout: 20_000 }).not.toBe(opening);

    await pauseButton(page).focus();
    await page.keyboard.press("Enter");
    await expect(playButton(page)).toBeFocused();
    // A move that was under way lands; then nothing changes, for longer than any frame stays.
    await page.waitForTimeout(1500);
    const paused = await boardOf(figure);
    await page.waitForTimeout(3000);
    expect(await boardOf(figure)).toBe(paused);

    await page.keyboard.press("Space");
    await expect(pauseButton(page)).toBeFocused();
    await expect.poll(() => boardOf(figure), { timeout: 20_000 }).not.toBe(paused);
  });

  test("the board takes no focus and no tab stop, and nothing is announced", async ({
    page,
  }) => {
    const figure = await loadedHero(page);

    expect(await page.evaluate(() => document.activeElement === document.body)).toBe(
      true,
    );
    const outsideInert = await figure
      .locator("button")
      .evaluateAll(
        (buttons) =>
          buttons.filter((button) => button.closest("[inert]") === null).length,
      );
    expect(outsideInert).toBe(0);
    await expect(page.locator("[aria-live], [role=status], [role=alert]")).toHaveCount(
      0,
    );
    // Tab reaches the page's links and the one button, and never the board.
    const reached: string[] = [];
    for (let stop = 0; stop < 12; stop += 1) {
      await page.keyboard.press("Tab");
      reached.push(
        await page.evaluate(
          () => document.activeElement?.getAttribute("aria-label") ?? "",
        ),
      );
    }
    expect(reached.filter((name) => /^(Point|Bar)/.test(name))).toEqual([]);
  });

  test("the hero plays with the API down, and the page asks the server for nothing", async ({
    page,
  }) => {
    const asked: string[] = [];
    page.on("request", (request) => {
      if (new URL(request.url()).pathname.startsWith("/api/v1/")) {
        asked.push(request.url());
      }
    });
    // The server is down: every call to the API fails (the dev server's own modules are
    // under /src/shared/api, which the pattern leaves alone).
    await page.route("**/api/v1/**", (route) => route.abort());

    const figure = await loadedHero(page);
    const opening = await boardOf(figure);

    await expect.poll(() => boardOf(figure), { timeout: 20_000 }).not.toBe(opening);
    await expect(page.getByRole("link", { name: "Play a bot" })).toBeVisible();
    expect(asked).toEqual([]);
  });
});

test("with reduced motion the hero shows a still position and waits for Play", async ({
  page,
}) => {
  const figure = await loadedHero(page);
  await expect(playButton(page)).toBeEnabled();
  const still = await boardOf(figure);
  expect(still).not.toMatch(/Point 6: 5 White checkers\|/);

  await page.waitForTimeout(3000);
  expect(await boardOf(figure)).toBe(still);

  await playButton(page).click();
  await expect(pauseButton(page)).toBeVisible();
  await expect.poll(() => boardOf(figure), { timeout: 15_000 }).not.toBe(still);
});

test("the three ways in and the two links lead where they say", async ({ page }) => {
  await loadedHero(page);

  await expect(page.getByRole("link", { name: "Documentation" })).toHaveAttribute(
    "href",
    /github\.com\/.*\.knowledge$/,
  );
  await expect(
    page.getByRole("link", { name: "Source code on GitHub" }),
  ).toHaveAttribute("href", /github\.com\/.*backgammon_ai$/);

  await page.getByRole("link", { name: "Play a bot" }).click();
  await expect(page).toHaveURL(/\/play$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Play backgammon" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Backgammon AI" }).click();
  await expect(page).toHaveURL(/\/$/);
  await page.getByRole("link", { name: "Watch the arena" }).click();
  await expect(page).toHaveURL(/\/arena$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "The arena" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Backgammon AI" }).click();
  await page.getByRole("link", { name: "See the leaderboard" }).click();
  await expect(page).toHaveURL(/\/leaderboard$/);
  await expect(
    page.getByRole("heading", { level: 1, name: "Leaderboard" }),
  ).toBeVisible();
});

test("the new-game page is one click from the landing page, in the header too", async ({
  page,
}) => {
  await loadedHero(page);

  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Play" })
    .click();

  await expect(page).toHaveURL(/\/play$/);
  await expect(page.getByRole("button", { name: "Start the game" })).toBeEnabled();
});

test("the landing page has no axe violations, still and playing", async ({ page }) => {
  await loadedHero(page);
  expect(await axeViolations(page)).toEqual([]);

  await playButton(page).click();
  await expect(pauseButton(page)).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);
});

test("the landing page fits a 390 px phone without scrolling sideways", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await loadedHero(page);

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
  expect(await axeViolations(page)).toEqual([]);
});
