import { useId } from "react";

import { defaultThemePreset, getThemePreset } from "../../domain/theme";
import { Board } from "../../shared/board";
import { ThemeProvider, usePreferredColorScheme } from "../../shared/theme";
import {
  ALL,
  boardLabel,
  type PlaygroundSelection,
  selectedFixtures,
  selectedPresets,
} from "./playground-selection";
import { PlaygroundForm } from "./PlaygroundForm";

/** Props of {@link Playground}. */
export interface PlaygroundProps {
  /** What to show, read from the page's URL. */
  readonly selection: PlaygroundSelection;
}

// Every text sits on a surface panel, whose contrast every preset guarantees.
const PANEL = "mx-4 rounded-2xl border border-ui-border bg-ui-surface py-4 sm:mx-0";

function countBoards(count: number): string {
  return count === 1 ? "1 board" : `${String(count)} boards`;
}

/**
 * The dev-only board playground (BG-17): every board fixture in every theme preset, as
 * the URL selects them, under a form that changes the URL. Each board wears its own
 * preset; the page around them wears the selected preset, or the system's default when
 * all are shown. Boards are 405 px wide where they fit, and as wide as the screen on a
 * phone, so their points are never narrower than 24 px.
 */
export function Playground({ selection }: PlaygroundProps) {
  const headingId = useId();
  const systemPreset = defaultThemePreset(usePreferredColorScheme());
  const pagePreset =
    selection.preset === ALL ? systemPreset : getThemePreset(selection.preset);
  const fixtures = selectedFixtures(selection);
  const presets = selectedPresets(selection);

  return (
    <ThemeProvider theme={pagePreset.theme} className="min-h-dvh">
      <div className="mx-auto grid max-w-[1280px] content-start gap-4 py-6 sm:px-4">
        <header className={`${PANEL} grid gap-1 px-6`}>
          <h1 className="text-[length:clamp(1.75rem,5vw,2.75rem)] leading-tight font-bold">
            Board playground
          </h1>
          <p className="text-ui-text-muted">
            Dev only: every board fixture in every theme preset, chosen in the URL.
            Production builds leave this page out.
          </p>
        </header>
        <main className="grid content-start gap-4">
          <PlaygroundForm selection={selection} className={PANEL} />
          {selection.notices.length > 0 && (
            <ul
              aria-label="Notices"
              className={`${PANEL} grid list-disc gap-1 pr-6 pl-10`}
            >
              {selection.notices.map((notice) => (
                <li key={notice}>{notice}</li>
              ))}
            </ul>
          )}
          <h2
            id={headingId}
            className="mx-4 w-fit rounded-xl bg-ui-surface px-4 py-1 text-lg font-semibold sm:mx-0"
          >
            {countBoards(fixtures.length * presets.length)}
          </h2>
          {/* No side padding on phones: a 390 px wide board keeps its points 24 px wide. */}
          <ul aria-labelledby={headingId} className="flex flex-wrap gap-4">
            {fixtures.flatMap((fixture) =>
              presets.map((preset) => {
                const label = boardLabel(fixture, preset);
                return (
                  <li key={label} className="w-full max-w-[405px]">
                    <ThemeProvider theme={preset.theme}>
                      <figure className="grid">
                        <Board
                          view={fixture}
                          viewer={selection.viewer}
                          homeSide={selection.homeSide}
                          label={label}
                        />
                        <figcaption className="m-2 rounded-lg bg-ui-surface px-3 py-2 text-sm">
                          <strong>{label}</strong>: {fixture.description}
                        </figcaption>
                      </figure>
                    </ThemeProvider>
                  </li>
                );
              }),
            )}
          </ul>
        </main>
      </div>
    </ThemeProvider>
  );
}
