import { act, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { readReplay } from "../../shared/api";
import { createHeroFeel } from "../../test/hero-feel";
import { renderWithProviders } from "../../test/render-app";
import { HeroFigure } from "./HeroFigure";
import recorded from "./landing-match.json";

const REPLAY = readReplay(recorded);

function renderFigure(load: () => Promise<typeof REPLAY>) {
  const { feel, scheduler } = createHeroFeel();
  const view = renderWithProviders(<HeroFigure feel={feel} load={load} />);
  return { scheduler, view };
}

describe("HeroFigure", () => {
  it("shows the opening board at once, and waits for the recording to play", async () => {
    let arrive: (replay: typeof REPLAY) => void = () => undefined;
    const load = () =>
      new Promise<typeof REPLAY>((resolve) => {
        arrive = resolve;
      });
    const { scheduler } = renderFigure(load);

    expect(
      screen.getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Play the replay" })).toBeDisabled();
    expect(screen.getByRole("figure")).toHaveAccessibleName(
      /which starts as soon as it has loaded/,
    );
    expect(scheduler.pending).toEqual([]);

    await act(async () => {
      arrive(REPLAY);
      await Promise.resolve();
    });

    expect(
      await screen.findByRole("button", { name: "Pause the replay" }),
    ).toBeEnabled();
    expect(screen.getByRole("figure")).toHaveAccessibleName(
      new RegExp(`between ${REPLAY.seats.white.displayName} \\(White\\)`),
    );
    expect(scheduler.pending).not.toEqual([]);
  });

  it("says that the recording could not load, and leaves the board as it was", async () => {
    renderFigure(() => Promise.reject(new Error("no chunk")));

    expect(
      await screen.findByRole("figure", { name: /could not be loaded/ }),
    ).toBeVisible();
    expect(screen.getByRole("button", { name: "Play the replay" })).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Point 6: 5 White checkers" }),
    ).toBeVisible();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("calls no server: the recording is a file of the page", async () => {
    const fetched = vi.spyOn(globalThis, "fetch");
    renderFigure(() => Promise.resolve(REPLAY));

    await screen.findByRole("button", { name: "Pause the replay" });

    expect(fetched).not.toHaveBeenCalled();
    fetched.mockRestore();
  });
});
