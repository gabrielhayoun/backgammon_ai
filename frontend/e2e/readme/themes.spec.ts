import { mkdir, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { THEME_PRESETS } from "../../src/domain/theme";
import { boardByName, boardName, playgroundUrl } from "../support/playground";
import { soundOff } from "../support/sound";
import { ASSETS_FOLDER } from "./support";

// The README's strip of themes (BG-79, FR-507): the same position, in each of the six
// presets, as the board playground draws it (the dev server, `make dev`'s page). One
// picture of the board for each preset, and the manifest that `compose.py` makes the strip
// from. The position is `on-the-bar`: checkers on the bar, a roll, the cube owned and
// borne-off checkers, so that every colour of a theme shows. See the BG-79 spec, Q005.

/** The playground's fixture: every part of the drawing is in it (BG-14). */
const FIXTURE = "on-the-bar";

const PLAYGROUND_URL = process.env.E2E_PLAYGROUND_URL ?? "http://localhost:3179";

test.use({
  baseURL: PLAYGROUND_URL,
  // The sound off, as in every suite (BG-85).
  storageState: soundOff(PLAYGROUND_URL),
  viewport: { width: 1000, height: 900 },
  // Twice the pixels: the strip scales each board down, and the edges stay crisp.
  deviceScaleFactor: 2,
});

test("one position in the six presets", async ({ page }) => {
  const folder = resolve(ASSETS_FOLDER, "themes");
  await rm(folder, { recursive: true, force: true });
  await mkdir(folder, { recursive: true });
  const themes: { id: string; name: string; file: string }[] = [];
  for (const preset of THEME_PRESETS) {
    const name = preset.theme.name;
    await page.goto(playgroundUrl({ fixture: FIXTURE, preset: preset.id }));
    const board = boardByName(page, boardName(FIXTURE, name));
    await expect(board).toBeVisible();
    await page.evaluate(async () => {
      await document.fonts.ready;
    });
    const file = `${preset.id}.png`;
    await board.screenshot({ path: resolve(folder, file), animations: "disabled" });
    themes.push({ id: preset.id, name, file });
  }
  await writeFile(
    resolve(folder, "themes.json"),
    `${JSON.stringify(themes, null, 2)}\n`,
  );
  expect(themes).toHaveLength(6);
});
