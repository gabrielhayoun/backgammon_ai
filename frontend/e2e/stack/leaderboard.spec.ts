import { expect, test } from "@playwright/test";

import { axeViolations } from "../support/axe";
import { readCatalogue } from "../support/bots";

// The leaderboard's numbers (BG-72, M5's fourth "done when"): each bot's rating and its
// points per game against PubEval with the interval, as the committed ratings report says
// them. The page shows what the server's catalogue sends, so the spec reads the catalogue
// and compares, and works out nothing (ADR-003); the sorting, the keyboard and the phone
// are `arena.spec.ts`'s.

const MINUS = "\u2212";

/** Points per game as the page writes them: a sign, two decimals, a real minus sign. */
function signed(value: number): string {
  return `${value < 0 ? MINUS : "+"}${Math.abs(value).toFixed(2)}`;
}

test("the leaderboard shows each bot's rating and its points per game against PubEval, with the interval", async ({
  page,
}) => {
  const { bots, ratings_run: run } = await readCatalogue(page);
  expect(run, "the server has a ratings report").not.toBeNull();
  await page.goto("/leaderboard");
  const table = page.getByRole("table");
  await expect(table).toBeVisible();
  await expect(table.getByRole("row")).toHaveCount(bots.length + 1);
  await expect(page.getByText(`Ratings report of ${run?.as_of ?? ""}.`)).toBeVisible();

  let measured = 0;
  for (const bot of bots) {
    const row = table.getByRole("row").filter({
      has: page.getByRole("rowheader", { name: bot.display_name, exact: true }),
    });
    if (bot.rating === null) {
      await expect(row).toContainText("Not rated");
      await expect(row).toContainText("Not measured");
      continue;
    }
    await expect(row).toContainText(String(Math.round(bot.rating.fibs_rating)));
    const record = bot.rating.vs_pubeval;
    if (record === null) {
      await expect(row).toContainText("Not measured");
      continue;
    }
    measured += 1;
    await expect(row).toContainText(
      `${signed(record.points_per_game)} (95% range ${signed(record.low)} to ${signed(record.high)})`,
    );
    expect(record.low).toBeLessThanOrEqual(record.points_per_game);
    expect(record.points_per_game).toBeLessThanOrEqual(record.high);
  }
  expect(measured, "the report measures bots against PubEval").toBeGreaterThanOrEqual(
    3,
  );
  expect(await axeViolations(page)).toEqual([]);
});
