import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { THEME_PRESETS } from "../../domain/theme";
import { readReplay } from "../../shared/api";
import { ThemeProvider } from "../../shared/theme";
import { axeViolations } from "../../test/axe";
import { createHeroFeel } from "../../test/hero-feel";
import { renderWithProviders, testQueryClient } from "../../test/render-app";
import recorded from "./landing-match.json";
import { LandingPage, type LandingLinks } from "./LandingPage";
import { DOCS_URL, REPOSITORY_URL } from "./landing-text";

const REPLAY = readReplay(recorded);

// The page knows no routes: plain anchors stand for the app's links.
const LINKS: LandingLinks = {
  play: (className, content) => (
    <a href="/play" className={className}>
      {content}
    </a>
  ),
  arena: (className, content) => (
    <a href="/arena" className={className}>
      {content}
    </a>
  ),
  leaderboard: (className, content) => (
    <a href="/leaderboard" className={className}>
      {content}
    </a>
  ),
};

const NEVER = () => new Promise<typeof REPLAY>(() => undefined);
const LOADED = () => Promise.resolve(REPLAY);

function page(load: () => Promise<typeof REPLAY>) {
  return <LandingPage links={LINKS} feel={createHeroFeel().feel} load={load} />;
}

describe("LandingPage", () => {
  it("says what the project is, before the hero has loaded", () => {
    renderWithProviders(page(NEVER));

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Backgammon, against AIs that learned to play",
      }),
    ).toBeVisible();
    expect(screen.getByText(/A complete backgammon game/)).toBeVisible();
    expect(screen.getByText(/nothing to sign up for/)).toBeVisible();
  });

  it("offers three ways in, as links", () => {
    renderWithProviders(page(NEVER));

    expect(screen.getByRole("link", { name: "Play a bot" })).toHaveAttribute(
      "href",
      "/play",
    );
    expect(screen.getByRole("link", { name: "Watch the arena" })).toHaveAttribute(
      "href",
      "/arena",
    );
    expect(screen.getByRole("link", { name: "See the leaderboard" })).toHaveAttribute(
      "href",
      "/leaderboard",
    );
  });

  it("links the documentation and the repository", () => {
    renderWithProviders(page(NEVER));

    expect(screen.getByRole("link", { name: "Documentation" })).toHaveAttribute(
      "href",
      DOCS_URL,
    );
    expect(screen.getByRole("link", { name: "Source code on GitHub" })).toHaveAttribute(
      "href",
      REPOSITORY_URL,
    );
  });

  it("puts the text before the hero, so that a phone reads it first", () => {
    renderWithProviders(page(NEVER));

    const heading = screen.getByRole("heading", { level: 1 });
    const figure = screen.getByRole("figure");

    expect(
      heading.compareDocumentPosition(figure) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(within(figure).queryByRole("link")).toBeNull();
  });

  it.each(THEME_PRESETS.map((preset) => [preset.theme.name, preset] as const))(
    "has no axe violation in %s, the hero playing",
    async (_name, preset) => {
      const view = render(
        <QueryClientProvider client={testQueryClient()}>
          <ThemeProvider theme={preset.theme}>{page(LOADED)}</ThemeProvider>
        </QueryClientProvider>,
      );
      await screen.findByRole("button", { name: "Pause the replay" });

      expect(await axeViolations(view.container)).toEqual([]);
    },
  );

  it("has no axe violation while the hero loads or when it cannot", async () => {
    const loading = renderWithProviders(page(NEVER));
    expect(await axeViolations(loading.container)).toEqual([]);
    loading.unmount();

    const failed = renderWithProviders(page(() => Promise.reject(new Error("x"))));
    await screen.findByRole("figure", { name: /could not be loaded/ });
    expect(await axeViolations(failed.container)).toEqual([]);
  });
});
