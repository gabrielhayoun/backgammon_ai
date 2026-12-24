import { expect, test } from "@playwright/test";

import { THEME_PRESETS } from "../src/domain/theme";
import { axeViolations } from "./support/axe";
import {
  EDITOR_PATH,
  field,
  openEditor,
  pageThemeVariable,
  previewThemeVariable,
  SETTINGS_PATH,
} from "./support/theme-editor";

// The settings page and the theme editor in real browsers (BG-42, BG-43): axe on both, the
// keyboard alone, a choice that survives a reload, and a link opened in a fresh browser
// context. The editor's visual baselines are in visual-theme-editor.spec.ts.

test.describe("the settings page", () => {
  test("lists the six presets and the system's default, and passes axe", async ({
    page,
  }) => {
    await page.goto(SETTINGS_PATH);

    await expect(
      page.getByRole("heading", { level: 1, name: "Settings" }),
    ).toBeVisible();
    await expect(
      page.getByRole("group", { name: "Choose a theme" }).getByRole("radio"),
    ).toHaveCount(THEME_PRESETS.length + 1);

    expect(await axeViolations(page)).toEqual([]);
  });

  test("chooses a theme with the arrow keys, and keeps it after a reload", async ({
    page,
  }) => {
    await page.goto(SETTINGS_PATH);
    const before = await pageThemeVariable(page, "--theme-ui-surface");

    await page.getByRole("radio", { name: "Match my system" }).focus();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("ArrowDown");

    await expect(page.getByRole("radio", { name: "Midnight" })).toBeChecked();
    const chosen = await pageThemeVariable(page, "--theme-ui-surface");
    expect(chosen).not.toBe(before);

    await page.reload();

    await expect(page.getByRole("radio", { name: "Midnight" })).toBeChecked();
    expect(await pageThemeVariable(page, "--theme-ui-surface")).toBe(chosen);
  });
});

test.describe("the theme editor", () => {
  test("passes axe", async ({ page }) => {
    await openEditor(page);

    expect(await axeViolations(page)).toEqual([]);
  });

  test("edits, saves and keeps a theme with the keyboard alone", async ({ page }) => {
    await openEditor(page);
    const surface = field(page, "Panel surface");
    const before = await previewThemeVariable(page, "--theme-ui-surface");

    await surface.focus();
    await page.keyboard.press("ControlOrMeta+A");
    await page.keyboard.type("#123456");

    await expect
      .poll(() => previewThemeVariable(page, "--theme-ui-surface"))
      .toBe("#123456");
    expect(before).not.toBe("#123456");
    // The page keeps the player's theme until the theme is saved.
    expect(await pageThemeVariable(page, "--theme-ui-surface")).toBe(before);

    await page.getByRole("button", { name: "Save theme" }).focus();
    await page.keyboard.press("Enter");

    await expect(page.getByText("Saved: this theme applies everywhere.")).toBeVisible();
    expect(await pageThemeVariable(page, "--theme-ui-surface")).toBe("#123456");

    await page.reload();

    await expect(field(page, "Theme name")).toHaveValue("Classic Tournament (custom)");
    expect(await pageThemeVariable(page, "--theme-ui-surface")).toBe("#123456");
  });

  test("warns about contrast and simulates colour blindness", async ({ page }) => {
    await openEditor(page);

    await field(page, "Text").fill("#f7f3e8");

    await expect(page.getByRole("list", { name: "Contrast warnings" })).toContainText(
      "Fails: UI text on surfaces",
    );
    const normal = await previewThemeVariable(page, "--theme-points-odd");

    await page.getByRole("radio", { name: "Protanopia (no red)" }).check();

    await expect(page.getByRole("figure")).toContainText("as seen with protanopia");
    expect(await previewThemeVariable(page, "--theme-points-odd")).not.toBe(normal);
    expect(await pageThemeVariable(page, "--theme-points-odd")).toBe(normal);
  });

  test("opens a theme exported as a link in a fresh browser", async ({
    page,
    browser,
    baseURL,
  }) => {
    await openEditor(page);
    await field(page, "Theme name").fill("Harbour night");
    await field(page, "Board bed").fill("#264653");
    const link = await page
      .getByRole("textbox", { name: "Link to this theme" })
      .inputValue();
    expect(link.startsWith(`${baseURL ?? ""}${EDITOR_PATH}#theme=v1.`)).toBe(true);

    const fresh = await browser.newContext();
    try {
      const other = await fresh.newPage();
      await other.goto(link);

      await expect(field(other, "Theme name")).toHaveValue("Harbour night");
      await expect(field(other, "Board bed")).toHaveValue("#264653");
      await expect(other.getByText(/Opened “Harbour night” from a link/)).toBeVisible();
      expect(await previewThemeVariable(other, "--theme-board-bed")).toBe("#264653");
    } finally {
      await fresh.close();
    }
  });

  test("refuses a link that is not a theme, and says why", async ({ page }) => {
    await openEditor(page, "#theme=v1.not-base64!");

    await expect(page.getByRole("alert")).toContainText("is not base64url text");
  });
});
