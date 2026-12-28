import { getThemePreset } from "../../domain/theme";
import { Board } from "../../shared/board";
import { ThemeProvider } from "../../shared/theme";
import {
  type ClipFrame,
  type ClipSettings,
  clipHighlights,
  clipView,
} from "./clip-frame";

/** The board's accessible name: the spec finds the board by it. */
export const CLIP_BOARD_LABEL = "Clip board";

/** Props of {@link ClipBoard}. */
export interface ClipBoardProps {
  /** The theme, the side at the bottom and the width. */
  readonly settings: ClipSettings;
  /** The position, the dice and the latest move to draw. */
  readonly frame: ClipFrame;
}

/**
 * The app's real board, at the width of a clip, drawing one frame of a recorded game: the
 * checkers where the engine left them, the dice the side rolled, and the two places of
 * the latest move outlined. It is read-only, as the board is when it is given no input.
 */
export function ClipBoard({ settings, frame }: ClipBoardProps) {
  const preset = getThemePreset(settings.preset);
  return (
    <ThemeProvider theme={preset.theme}>
      <div style={{ width: settings.width }}>
        <Board
          view={clipView(frame)}
          viewer={settings.viewer}
          highlights={clipHighlights(frame, settings.viewer)}
          label={CLIP_BOARD_LABEL}
        />
      </div>
    </ThemeProvider>
  );
}
