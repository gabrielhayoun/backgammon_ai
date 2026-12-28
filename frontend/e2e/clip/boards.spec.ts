import { mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import { getThemePreset } from "../../src/domain/theme";
import { soundOff } from "../support/sound";
import { boardsFolder, clipFolder } from "./support";

// The board of each position of a clip (BG-89): the app's real board, on the dev page
// `dev/clip.html`, in muted headless Chromium, drawn at the clip's width. One picture for
// each frame of the clip's data, and the manifest and the theme's colours that
// `compose_clip.py` lays the pictures out with. Two frames that draw the same thing share
// one picture.

/** The theme the board wears: dark, so the clip reads well on a phone at night. */
const PRESET = "midnight";

const BASE_URL = process.env.CLIP_URL ?? "http://localhost:3189";
const WIDTH = Number(process.env.CLIP_WIDTH ?? "1080");

/** The page's function that draws a frame, which `main.tsx` installs. */
type ClipWindow = Window & { showClipFrame?: (frame: unknown) => void };

interface ClipFrame {
  readonly position: unknown;
  readonly dice: unknown;
  readonly move: unknown;
}

interface ClipData {
  readonly viewer: string;
  readonly frames: readonly ClipFrame[];
}

test.use({
  baseURL: BASE_URL,
  // The sound off, as in every suite (BG-85).
  storageState: soundOff(BASE_URL),
  viewport: { width: WIDTH, height: Math.ceil(WIDTH * 1.4) },
});

test("each position of the clip on the real board", async ({ page }) => {
  const clip = JSON.parse(
    await readFile(resolve(clipFolder(), "clip.json"), "utf-8"),
  ) as ClipData;
  const folder = boardsFolder();
  await rm(folder, { recursive: true, force: true });
  await mkdir(folder, { recursive: true });

  await page.goto(
    `/dev/clip?preset=${PRESET}&viewer=${clip.viewer}&width=${String(WIDTH)}`,
  );
  await page.waitForFunction(
    () => typeof (window as ClipWindow).showClipFrame === "function",
  );
  const board = page.getByRole("group", { name: "Clip board", exact: true });

  const files = new Map<string, string>();
  const names: string[] = [];
  for (const frame of clip.frames) {
    const drawn = { position: frame.position, dice: frame.dice, move: frame.move };
    const key = JSON.stringify(drawn);
    let file = files.get(key);
    if (file === undefined) {
      await page.evaluate((data: unknown) => {
        (window as ClipWindow).showClipFrame?.(data);
      }, drawn);
      await page.evaluate(async () => {
        await document.fonts.ready;
        await new Promise((done) => {
          requestAnimationFrame(() => {
            requestAnimationFrame(done);
          });
        });
      });
      await expect(board).toBeVisible();
      file = `board-${String(files.size + 1).padStart(4, "0")}.png`;
      await board.screenshot({ path: resolve(folder, file), animations: "disabled" });
      files.set(key, file);
    }
    names.push(file);
  }

  const { theme } = getThemePreset(PRESET);
  await writeFile(resolve(folder, "boards.json"), `${JSON.stringify(names)}\n`);
  await writeFile(
    resolve(folder, "theme.json"),
    `${JSON.stringify(
      {
        name: theme.name,
        background:
          theme.background.kind === "gradient"
            ? theme.background.stops
            : [theme.board.frame, theme.board.bed],
        ui: theme.ui,
        checkers: {
          white: theme.checkers.white.fill,
          black: theme.checkers.black.fill,
        },
      },
      null,
      2,
    )}\n`,
  );
  expect(names).toHaveLength(clip.frames.length);
});
