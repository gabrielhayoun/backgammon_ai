import { mkdir, rm, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

import type { Locator, Page } from "@playwright/test";

// What the two specs of the README's assets share (BG-79): the demo's window, where the
// screenshots go, and the manifest that tells `compose.py` how to put them together. The
// specs only take pictures; the animation is composed afterwards, from files, so that two
// runs on the same code give the same pictures and the same animation.

/**
 * The browser's window. It is taller than any page the demo shows, so that a picture can
 * be cut from anywhere in a page without scrolling; the page's column is 848 px wide.
 */
export const DEMO_VIEWPORT = { width: 1200, height: 2600 } as const;

/** The part of the page that a picture shows, in CSS pixels: the column and a margin. */
export const PICTURE = { left: 168, width: 864, height: 700 } as const;

/** Where the screenshots and their manifest go: git-ignored, under `frontend/`. */
export const ASSETS_FOLDER = resolve(
  process.env.README_ASSETS_DIR ?? resolve(import.meta.dirname, "../../readme-assets"),
);

/** One picture of the demo, with what `compose.py` writes on it and how long it stays. */
export interface DemoFrame {
  /** The screenshot's file name, in the demo's folder. */
  readonly file: string;
  /** The step of the demo, from 1, which the caption numbers. */
  readonly step: number;
  /** The words under the picture: what the visitor is looking at. */
  readonly caption: string;
  /** How long the picture stays, in milliseconds. */
  readonly ms: number;
}

/** A picture of the demo to take: what it says, and where in the page it is cut. */
export interface ShotOptions extends Omit<DemoFrame, "file"> {
  /** The element that the picture is placed by; the top of the page when left out. */
  readonly from?: Locator;
  /** How far above that element's top the picture starts, in CSS pixels. */
  readonly above?: number;
  /**
   * Whether to wait for two paints first, which a page whose clock the test has paused
   * cannot give; `true` unless left out.
   */
  readonly settled?: boolean;
  /**
   * Whether the page stays as it is, so that pictures are taken until two in a row are
   * the same: a browser can paint a rounded corner a shade differently the first time.
   * `true` unless left out; a page that changes by itself (a match being watched) is
   * taken once, at the moment the test chose.
   */
  readonly still?: boolean;
}

/** The most pictures taken of a page that stays as it is, before the last one is kept. */
const MOST_PICTURES = 6;

/**
 * Takes the demo's screenshots, numbered in the order they are taken, and writes the
 * manifest that lists them. A picture is a fixed window of the page, placed by an element:
 * what a visitor sees after scrolling to it.
 */
export class FrameRecorder {
  readonly folder = resolve(ASSETS_FOLDER, "demo");
  private readonly page: Page;
  private readonly frames: DemoFrame[] = [];

  constructor(page: Page) {
    this.page = page;
  }

  /** Empties the demo's folder: a run starts from nothing. */
  async start(): Promise<void> {
    await rm(this.folder, { recursive: true, force: true });
    await mkdir(this.folder, { recursive: true });
  }

  /**
   * Waits until the page has stopped changing, then takes one picture.
   *
   * @param options - Its step, caption, duration and place.
   */
  async shot({
    from,
    above = 0,
    settled = true,
    still = true,
    ...frame
  }: ShotOptions): Promise<void> {
    const page = this.page;
    // No pointer over a button, every transition over (a badge or a border that is a
    // shade from its colour looks the same in two pictures in a row, and not in two
    // runs) and the next two paints done: nothing is half way.
    await page.mouse.move(0, 0);
    await page.evaluate(async (paints: boolean) => {
      await document.fonts.ready;
      if (paints) {
        const running = document
          .getAnimations()
          .filter((animation) =>
            Number.isFinite(animation.effect?.getComputedTiming().endTime ?? 0),
          );
        await Promise.all(
          running.map((animation) => animation.finished.catch(() => null)),
        );
        await new Promise((done) => {
          requestAnimationFrame(() => {
            requestAnimationFrame(done);
          });
        });
      }
    }, settled);
    let top = 0;
    if (from !== undefined) {
      const box = await from.boundingBox();
      if (box === null) {
        throw new Error("The element that places the picture is not on the page.");
      }
      // The box is measured from the top of the window, which is where the clip starts.
      top = Math.max(0, Math.round(box.y - above));
    }
    const file = `frame-${String(this.frames.length + 1).padStart(2, "0")}.png`;
    const clip = {
      x: PICTURE.left,
      y: top,
      width: PICTURE.width,
      height: PICTURE.height,
    };
    let picture = await page.screenshot({ animations: "disabled", clip });
    for (let more = 1; still && more < MOST_PICTURES; more += 1) {
      const again = await page.screenshot({ animations: "disabled", clip });
      const same = again.equals(picture);
      picture = again;
      if (same) {
        break;
      }
    }
    await writeFile(resolve(this.folder, file), picture);
    this.frames.push({ file, ...frame });
  }

  /** How many pictures have been taken. */
  get count(): number {
    return this.frames.length;
  }

  /** Writes the manifest, `demo/frames.json`. */
  async finish(): Promise<void> {
    await writeFile(
      resolve(this.folder, "frames.json"),
      `${JSON.stringify(this.frames, null, 2)}\n`,
    );
  }
}
