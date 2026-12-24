import { test } from "@playwright/test";

import { FIXTURE_IDS } from "./support/fixtures";
import { boardName, expectBoards, playgroundUrl } from "./support/playground";

// The playground with every fixture (BG-17 I004), on Chromium only, like every
// `*-fixtures.spec.ts` (playwright.config.ts): 66 boards make a heavy page, and the
// order of a list does not depend on the engine.

test("the playground shows every fixture in one preset, in catalogue order", async ({
  page,
}) => {
  test.slow();
  await page.goto(playgroundUrl({ fixture: "all", preset: "midnight" }));

  await expectBoards(
    page,
    FIXTURE_IDS.map((id) => boardName(id, "Midnight")),
  );
});
