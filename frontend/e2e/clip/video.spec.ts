import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

import { expect, test } from "@playwright/test";

import { clipFolder, clipName } from "./support";

// The clip as a WebM (BG-89), by Playwright's own video recorder (the ffmpeg it keeps in
// its browser cache, nothing installed globally): the page that `compose_clip.py` wrote
// shows the composed pictures, each for its time, and the recorder films it. The recording
// runs in real time, so a 40 second clip takes 40 seconds. Muted headless Chromium, and
// nothing in the page makes a sound.

/** The video's size: 720 x 1280, 9:16, which Playwright's recorder encodes at a modest rate. */
const VIDEO = { width: 720, height: 1280 } as const;

test.use({ viewport: VIDEO, video: { mode: "on", size: VIDEO } });

test("the composed pictures, in time, as a WebM", async ({ page }) => {
  await page.goto(pathToFileURL(resolve(clipFolder(), "player.html")).href);
  await page.waitForSelector("body[data-ready='true']");
  await page.waitForSelector("body[data-done='true']", { timeout: 120_000 });
  const video = page.video();
  expect(video).not.toBeNull();
  await page.close();
  await video?.saveAs(resolve(clipFolder(), `${clipName()}.webm`));
});
