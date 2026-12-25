import { expect, type Locator, type Page } from "@playwright/test";

import { openFromHeader } from "./matches";

// The history page and the replay viewer (BG-45) as a person uses them, for the M3 specs
// (BG-46): by role and accessible name (TY740), never by a test id or a class.

/** The list of the guest's matches on the history page, empty when there is none. */
export function historyRows(page: Page): Locator {
  return page.getByRole("list", { name: "Your matches" }).getByRole("listitem");
}

/**
 * Opens the history from the header, and the replay of its first (newest) match from the
 * row's link.
 *
 * @param page - A page of the guest that played the match.
 * @returns The replay viewer that opened, at its first event.
 */
export async function openTheNewestReplay(page: Page): Promise<ReplayViewer> {
  await openFromHeader(page, "History");
  await page
    .getByRole("link", { name: /^Replay the / })
    .first()
    .click();
  const viewer = new ReplayViewer(page);
  await viewer.untilShown();
  return viewer;
}

/** The replay viewer of a page: the board, the controls and the line that says the event. */
export class ReplayViewer {
  readonly page: Page;

  constructor(page: Page) {
    this.page = page;
  }

  /** The page's title, such as `Replay: 1-point match: Guest 7F3A (White) against Random (Black)`. */
  get title(): Locator {
    return this.page.getByRole("heading", { level: 1, name: /^Replay: / });
  }

  /** The board, read-only, at the event shown. */
  get board(): Locator {
    return this.page.getByRole("group", { name: "Replay board" });
  }

  /** The score line of the match at the event shown. */
  get score(): Locator {
    return this.page.getByText(/^Score: White \d+, Black \d+/);
  }

  /** The polite line that says the event shown, such as `Event 3 of 7: ...`. */
  get announcement(): Locator {
    return this.page.getByRole("status", { name: "Current event" });
  }

  /** The scrubber over every event. */
  get scrubber(): Locator {
    return this.page.getByRole("slider", { name: "Event" });
  }

  /** The list of the match's events in words. */
  get events(): Locator {
    return this.page.getByRole("list", { name: "Events" }).getByRole("listitem");
  }

  /**
   * A button of the controls, such as `Next event` or `End`.
   *
   * @param name - The button's exact name.
   */
  button(name: string): Locator {
    return this.page.getByRole("button", { name, exact: true });
  }

  /** Waits until the replay has loaded and the viewer is drawn. */
  async untilShown(): Promise<void> {
    await expect(this.title).toBeVisible();
    await expect(this.announcement).toBeVisible();
  }

  /**
   * Reads where the viewer stands from its live line.
   *
   * @returns The `seq` of the event shown (the first is 1), and how many events there are.
   */
  async place(): Promise<{ readonly frame: number; readonly count: number }> {
    const line = (await this.announcement.textContent()) ?? "";
    const match = /^Event (\d+) of (\d+): /.exec(line);
    if (match === null) {
      throw new Error(`Not an announcement of the replay: ${line}`);
    }
    return { frame: Number(match[1]), count: Number(match[2]) };
  }

  /**
   * Presses one of the step buttons and waits until the viewer has moved to the event
   * that it should show.
   *
   * @param name - The button's exact name.
   * @param frame - The `seq` the viewer should show afterwards.
   */
  async step(name: string, frame: number): Promise<void> {
    await this.button(name).click();
    await expect(this.announcement).toHaveText(
      new RegExp(`^Event ${String(frame)} of \\d+: `),
    );
  }
}
