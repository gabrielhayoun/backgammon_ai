import { expect, type Locator, type Page } from "@playwright/test";

/** The settings page of the app, and the theme editor under it (BG-42, BG-43). */
export const SETTINGS_PATH = "/settings";
export const EDITOR_PATH = "/settings/theme";

/**
 * Finds a text field by its exact label: the colour pickers beside the hex fields have
 * names that start with the same words, such as `Text, colour picker`.
 *
 * @param page - The editor.
 * @param name - The field's label, such as `Board bed`.
 * @returns The field.
 */
export function field(page: Page, name: string): Locator {
  return page.getByRole("textbox", { name, exact: true });
}

/**
 * Reads a theme variable of the page's own theme: the first theme root of the document
 * is the app's; the strips of the picker and the editor's preview nest inside it.
 *
 * @param page - A page of the app.
 * @param name - The variable, such as `--theme-ui-surface`.
 * @returns Its value.
 */
export async function pageThemeVariable(page: Page, name: string): Promise<string> {
  return page
    .getByTestId("theme-root")
    .first()
    .evaluate((root, variable) => root.style.getPropertyValue(variable), name);
}

/**
 * Reads a theme variable of the editor's preview, which wears the draft's theme.
 *
 * @param page - The editor.
 * @param name - The variable, such as `--theme-board-bed`.
 * @returns Its value.
 */
export async function previewThemeVariable(page: Page, name: string): Promise<string> {
  return page
    .getByRole("figure")
    .getByTestId("theme-root")
    .evaluate((root, variable) => root.style.getPropertyValue(variable), name);
}

/**
 * Opens the editor and waits until it is drawn.
 *
 * @param page - A fresh page.
 * @param hash - The address's fragment, such as `#theme=v1.…`; none by default.
 * @returns The editor's preview, which wears the draft's theme.
 */
export async function openEditor(page: Page, hash = ""): Promise<Locator> {
  await page.goto(`${EDITOR_PATH}${hash}`);
  await expect(
    page.getByRole("heading", { level: 1, name: "Theme editor" }),
  ).toBeVisible();
  const preview = page.getByRole("figure");
  await expect(preview).toBeVisible();
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
  return preview;
}
