import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";

import {
  backgroundToCss,
  COLOR_TOKENS,
  getThemePreset,
  type ThemeV1,
} from "../../domain/theme";
import { BACKGROUND_IMAGE_URLS } from "./background-images";
import { ThemeProvider } from "./ThemeProvider";
import { useTheme } from "./use-theme";

const classic = getThemePreset("classic-tournament").theme;
const midnight = getThemePreset("midnight").theme;

function ThemeName() {
  return <p>Theme: {useTheme().name}</p>;
}

function NoteForm({ theme }: { readonly theme: ThemeV1 }) {
  return (
    <ThemeProvider theme={theme}>
      <label>
        Note <input />
      </label>
    </ThemeProvider>
  );
}

function ClickCounter({ className }: { readonly className?: string }) {
  const [count, setCount] = useState(0);
  return (
    <ThemeProvider theme={classic} {...(className === undefined ? {} : { className })}>
      <button
        type="button"
        onClick={() => {
          setCount(count + 1);
        }}
      >
        Clicked {count} times
      </button>
    </ThemeProvider>
  );
}

// The provider's contract is the set of variables on the element it renders (ADR-008);
// that element has no role or name, so it is found by its test id (TY740).
function themeRoot(): HTMLElement {
  return screen.getByTestId("theme-root");
}

describe("ThemeProvider", () => {
  it("sets every colour token of the theme as a CSS variable on its element", () => {
    render(
      <ThemeProvider theme={midnight}>
        <ThemeName />
      </ThemeProvider>,
    );

    for (const token of COLOR_TOKENS) {
      expect(themeRoot().style.getPropertyValue(token.cssVariable)).toBe(
        token.read(midnight),
      );
    }
  });

  it("paints the theme's background and sets its colour scheme and text colour", () => {
    render(
      <ThemeProvider theme={midnight}>
        <ThemeName />
      </ThemeProvider>,
    );

    expect(themeRoot().style.getPropertyValue("--theme-background")).toBe(
      backgroundToCss(midnight.background, BACKGROUND_IMAGE_URLS),
    );
    expect(themeRoot().style.getPropertyValue("background")).toBe(
      "var(--theme-background)",
    );
    expect(themeRoot().style.colorScheme).toBe("dark");
    expect(themeRoot()).toHaveClass("text-ui-text");
  });

  it("adds the classes it is given, for layout", () => {
    render(
      <ThemeProvider theme={classic} className="min-h-dvh">
        <ThemeName />
      </ThemeProvider>,
    );

    expect(themeRoot()).toHaveClass("text-ui-text", "min-h-dvh");
    expect(themeRoot().style.colorScheme).toBe("light");
  });

  it("re-themes in place: same element, new variables, and nothing inside remounts", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<NoteForm theme={classic} />);
    const root = themeRoot();
    await user.type(screen.getByRole("textbox", { name: "Note" }), "kept");

    rerender(<NoteForm theme={midnight} />);

    expect(themeRoot()).toBe(root);
    expect(root.style.getPropertyValue("--theme-ui-surface")).toBe(midnight.ui.surface);
    expect(screen.getByRole("textbox", { name: "Note" })).toHaveValue("kept");
  });

  it.each([
    ["without", undefined],
    ["with", "min-h-dvh"],
  ])(
    "keeps the same theme when its parent re-renders, %s extra classes",
    async (_with, className) => {
      const user = userEvent.setup();
      render(<ClickCounter {...(className === undefined ? {} : { className })} />);
      const root = themeRoot();

      await user.click(screen.getByRole("button", { name: "Clicked 0 times" }));
      await user.click(screen.getByRole("button", { name: "Clicked 1 times" }));

      expect(
        screen.getByRole("button", { name: "Clicked 2 times" }),
      ).toBeInTheDocument();
      expect(themeRoot()).toBe(root);
      expect(root.style.getPropertyValue("--theme-ui-surface")).toBe(
        classic.ui.surface,
      );
    },
  );

  it("lets an inner provider re-theme its own subtree only", () => {
    render(
      <ThemeProvider theme={classic}>
        <ThemeName />
        <ThemeProvider theme={midnight}>
          <ThemeName />
        </ThemeProvider>
      </ThemeProvider>,
    );
    const [outer, inner] = screen.getAllByTestId("theme-root");

    expect(outer?.style.getPropertyValue("--theme-ui-surface")).toBe(
      classic.ui.surface,
    );
    expect(inner?.style.getPropertyValue("--theme-ui-surface")).toBe(
      midnight.ui.surface,
    );
    expect(
      within(inner ?? document.body).getByText("Theme: Midnight"),
    ).toBeInTheDocument();
    expect(screen.getByText("Theme: Classic Tournament")).toBeInTheDocument();
  });
});

describe("useTheme", () => {
  it("gives components the theme of the nearest provider", () => {
    render(
      <ThemeProvider theme={classic}>
        <ThemeName />
      </ThemeProvider>,
    );

    expect(screen.getByText("Theme: Classic Tournament")).toBeInTheDocument();
  });

  it("throws outside a provider", () => {
    // React reports the render error on the console as well; keep the output clean.
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);

    expect(() => render(<ThemeName />)).toThrow(
      "useTheme() needs a ThemeProvider above it.",
    );
    consoleError.mockRestore();
  });
});
