import {
  type BoardView,
  CENTERED_CUBE,
  countPips,
  createBoardPosition,
  NO_DICE,
  PIP_NUMBER_COUNT,
} from "../domain/board";
import { defaultThemePreset } from "../domain/theme";
import { Board } from "../shared/board";
import { ThemeProvider, usePreferredColorScheme } from "../shared/theme";

// Each side's checkers at the start of a game, by its own pip numbers. This is display
// data for the M1 preview, not a rule: from M2 every position comes from the server.
const OPENING_STACKS: ReadonlyMap<number, number> = new Map([
  [24, 2],
  [13, 5],
  [8, 3],
  [6, 5],
]);
const OPENING_COUNTS = Array.from(
  { length: PIP_NUMBER_COUNT },
  (_, pipNumber) => OPENING_STACKS.get(pipNumber) ?? 0,
);
const OPENING_BOARD: BoardView = Object.freeze({
  position: createBoardPosition({ white: OPENING_COUNTS, black: OPENING_COUNTS }),
  dice: NO_DICE,
  cube: CENTERED_CUBE,
});

export function App() {
  // Until players choose a theme (M3), the preset follows the system's light or dark
  // setting, and switching it re-themes the page in place.
  const preset = defaultThemePreset(usePreferredColorScheme());

  return (
    <ThemeProvider theme={preset.theme} className="min-h-dvh">
      {/* No side padding on phones: a 390 px wide board keeps its points 24 px wide. */}
      <main className="mx-auto grid w-full max-w-4xl content-start gap-4 py-6 sm:px-6">
        <header className="mx-4 grid gap-1 rounded-2xl border border-ui-border bg-ui-surface px-6 py-4 sm:mx-0">
          <h1 className="text-[length:clamp(1.75rem,5vw,2.75rem)] leading-tight font-bold">
            Backgammon AI
          </h1>
          <p className="text-ui-text-muted">
            The board, set up for a new game. Playing arrives in milestone M2.
          </p>
        </header>
        <Board view={OPENING_BOARD} viewer="white" />
        <p className="mx-4 rounded-xl border border-ui-border bg-ui-surface px-4 py-2 sm:mx-0">
          {`Pip counts: White ${String(countPips(OPENING_BOARD.position, "white"))}, Black ${String(countPips(OPENING_BOARD.position, "black"))}`}
        </p>
      </main>
    </ThemeProvider>
  );
}
