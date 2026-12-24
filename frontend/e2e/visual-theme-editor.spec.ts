import { expect, test } from "@playwright/test";

import { field, openEditor, previewThemeVariable } from "./support/theme-editor";
import { skipOutsideTheImage } from "./support/visual";
import { EDITOR_BASELINES } from "./support/visual-matrix";

// The theme editor's visual baselines (BG-43 Q008): the preview's box, in a theme edited
// by hand and through a colour-blind simulation. Chromium only, like the goldens: what
// these add is the editor, not another engine. The editor's page is never shot, whose
// text and layout change with every label; axe and the behaviour specs cover it.

test.describe("the theme editor's preview", () => {
  skipOutsideTheImage();
  test.skip(
    ({ browserName }) => browserName !== "chromium",
    "The editor's baselines are made on Chromium only.",
  );

  async function editedPreview(page: Parameters<typeof openEditor>[0]) {
    const preview = await openEditor(page);
    await field(page, "Board bed").fill("#264653");
    await field(page, "White checker fill").fill("#e9c46a");
    await field(page, "Odd points").fill("#e76f51");
    await expect
      .poll(() => previewThemeVariable(page, "--theme-points-odd"))
      .toBe("#e76f51");
    return preview;
  }

  test("matches its baseline in an edited theme", async ({ page }) => {
    const preview = await editedPreview(page);

    await expect(preview).toHaveScreenshot(EDITOR_BASELINES.edited.split("/"));
  });

  test("matches its baseline through deuteranopia", async ({ page }) => {
    const preview = await editedPreview(page);

    await page.getByRole("radio", { name: "Deuteranopia (no green)" }).check();
    await expect(preview).toContainText("as seen with deuteranopia");

    await expect(preview).toHaveScreenshot(EDITOR_BASELINES.deuteranopia.split("/"));
  });
});
