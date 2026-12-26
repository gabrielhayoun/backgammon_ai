import { act, screen } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { readReplay } from "../../shared/api";
import type { Replay } from "../../shared/match";
import { createHeroFeel, type HeroFeelOptions } from "../../test/hero-feel";
import { renderWithProviders } from "../../test/render-app";
import recorded from "./landing-match.json";
import { dwellMs, END_HOLD_MS, REDUCED_DWELL_MS, stillIndex } from "./hero-player";
import { HeroPlayer } from "./HeroPlayer";

const REPLAY: Replay = readReplay(recorded);

function renderHero(options?: HeroFeelOptions) {
  const { feel, scheduler } = createHeroFeel(options);
  const view = renderWithProviders(<HeroPlayer replay={REPLAY} feel={feel} />);
  return { feel, scheduler, view };
}

/** What every place of the board holds, and its dice, in the words the board gives them. */
function boardNow(): string {
  const places = screen
    .getAllByRole("button")
    .map((button) => button.getAttribute("aria-label") ?? button.textContent)
    .filter((name) => /^(Point|Bar|White's tray|Black's tray)/.test(name));
  return `${places.join("|")}#${diceOnBoard() ?? "no dice"}`;
}

function toggle() {
  return screen.getByRole("button", { name: /the replay$/ });
}

/** Lets the frames from `from` up to, not including, `to` stay as long as they do. */
function stayThrough(
  scheduler: { advance: (ms: number) => void },
  from: number,
  to: number,
  { reducedMotion = false, factor = 1 } = {},
) {
  for (let index = from; index < to; index += 1) {
    const frame = REPLAY.frames[index];
    if (frame === undefined) {
      throw new Error(`No frame ${String(index)}.`);
    }
    act(() => {
      scheduler.advance(
        dwellMs(frame, {
          factor,
          reducedMotion,
          isLast: index === REPLAY.frames.length - 1,
        }),
      );
    });
  }
}

function indexOfFirst(type: string): number {
  const index = REPLAY.frames.findIndex((frame) => frame.event.type === type);
  expect(index).toBeGreaterThan(0);
  return index;
}

/** The dice a frame's roll names, as the board names them. */
function diceOfFrame(index: number): string {
  const event = REPLAY.frames[index]?.event;
  if (event?.type !== "dice_rolled") {
    throw new Error(`Frame ${String(index)} is no roll.`);
  }
  const [first, second] = event.dice;
  const side = event.side === "white" ? "White" : "Black";
  return `${side}'s dice: ${String(first)} and ${String(second)}`;
}

function diceOnBoard(): string | null {
  return (
    screen.queryByRole("img", { name: /'s dice: / })?.getAttribute("aria-label") ?? null
  );
}

describe("HeroPlayer", () => {
  it("starts playing the recording at once, from the opening set-up", () => {
    renderHero();

    expect(toggle()).toHaveAccessibleName("Pause the replay");
    expect(
      screen.getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(diceOnBoard()).toBeNull();
  });

  it("follows the recording: the dice it rolled, then the play made, then the next roll", () => {
    const { scheduler } = renderHero();
    const roll = indexOfFirst("dice_rolled");

    stayThrough(scheduler, 0, roll);
    const before = boardNow();
    expect(diceOnBoard()).toBe(diceOfFrame(roll));

    stayThrough(scheduler, roll, roll + 2);
    expect(diceOnBoard()).toBe(diceOfFrame(roll + 2));
    expect(boardNow()).not.toBe(before);
  });

  it("changes the board as the recording plays, one frame at a time", () => {
    const { scheduler } = renderHero();
    const opening = boardNow();

    stayThrough(scheduler, 0, 60);

    expect(boardNow()).not.toBe(opening);
  });

  it("pauses where it is, and plays on from there", async () => {
    const { scheduler } = renderHero();
    const roll = indexOfFirst("dice_rolled");
    stayThrough(scheduler, 0, roll);
    expect(diceOnBoard()).toBe(diceOfFrame(roll));

    await userEvent.click(toggle());

    expect(toggle()).toHaveAccessibleName("Play the replay");
    act(() => {
      scheduler.advance(60_000);
    });
    expect(diceOnBoard()).toBe(diceOfFrame(roll));
    await userEvent.click(toggle());
    expect(toggle()).toHaveAccessibleName("Pause the replay");
    stayThrough(scheduler, roll, roll + 2);
    expect(diceOnBoard()).toBe(diceOfFrame(roll + 2));
  });

  it("works from the keyboard: the button takes Enter and Space", async () => {
    renderHero();
    toggle().focus();

    await userEvent.keyboard("{Enter}");
    expect(toggle()).toHaveAccessibleName("Play the replay");
    await userEvent.keyboard(" ");
    expect(toggle()).toHaveAccessibleName("Pause the replay");
    expect(toggle()).toHaveFocus();
  });

  it("loops: after the last position it holds, it starts again from the opening set-up", () => {
    const { scheduler } = renderHero();
    const opening = boardNow();
    const last = REPLAY.frames.length - 1;

    stayThrough(scheduler, 0, last);
    const final = boardNow();
    expect(final).not.toBe(opening);
    act(() => {
      scheduler.advance(END_HOLD_MS - 1);
    });
    expect(boardNow()).toBe(final);
    act(() => {
      scheduler.advance(1);
    });

    expect(boardNow()).toBe(opening);
    expect(toggle()).toHaveAccessibleName("Pause the replay");
    stayThrough(scheduler, 0, 2);
    expect(diceOnBoard()).toBeNull();
    stayThrough(scheduler, 2, indexOfFirst("dice_rolled") + 1);
    expect(diceOnBoard()).not.toBeNull();
  });

  it("waits on a still position with reduced motion, and plays when asked", async () => {
    const { scheduler } = renderHero({ reducedMotion: true });
    const still = boardNow();

    expect(toggle()).toHaveAccessibleName("Play the replay");
    expect(still).not.toContain("Point 6: 5 White checkers|");
    act(() => {
      scheduler.advance(60_000);
    });
    expect(boardNow()).toBe(still);
    expect(scheduler.pending).toEqual([]);

    await userEvent.click(toggle());
    expect(toggle()).toHaveAccessibleName("Pause the replay");
    expect(scheduler.pending).toEqual([REDUCED_DWELL_MS]);
    act(() => {
      scheduler.advance(REDUCED_DWELL_MS);
    });

    expect(boardNow()).not.toBe(still);
    expect(stillIndex(REPLAY.frames)).toBeGreaterThan(0);
  });

  it("moves no checker between positions with reduced motion", async () => {
    const { scheduler } = renderHero({ reducedMotion: true });
    await userEvent.click(toggle());

    act(() => {
      scheduler.advance(REDUCED_DWELL_MS);
    });

    // Every step of the queue is a timer: with reduced motion only the clock's is left.
    expect(scheduler.pending).toEqual([REDUCED_DWELL_MS]);
  });

  it("follows the guest's animation speed", () => {
    const { scheduler } = renderHero({ factor: 0.5 });
    const first = REPLAY.frames[0];
    if (first === undefined) {
      throw new Error("No frames.");
    }

    expect(scheduler.pending).toEqual([
      dwellMs(first, { factor: 0.5, reducedMotion: false, isLast: false }),
    ]);
  });

  it("says what it is in words, once: a named figure, nothing live", () => {
    const { view } = renderHero();
    const { white, black } = REPLAY.seats;

    const figure = screen.getByRole("figure", {
      name: `A recorded game of backgammon between ${white.displayName} (White) and ${black.displayName} (Black), replayed on a loop. Use the button below to pause it.`,
    });
    expect(figure.querySelector("[inert]")).not.toBeNull();
    expect(view.container.querySelector("[aria-live]")).toBeNull();
    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("takes no focus, before or while it plays", () => {
    const { scheduler } = renderHero();

    stayThrough(scheduler, 0, 10);

    expect(document.body).toHaveFocus();
  });

  it("stops its clock when it goes away", () => {
    const { scheduler, view } = renderHero();
    expect(scheduler.pending).not.toEqual([]);

    view.unmount();

    expect(scheduler.pending).toEqual([]);
  });
});
