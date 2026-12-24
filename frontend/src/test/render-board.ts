import { render, type RenderResult } from "@testing-library/react";
import { createElement, type ReactElement } from "react";

import { getThemePreset, type ThemeV1 } from "../domain/theme";
import { Board, type BoardProps } from "../shared/board";
import { ThemeProvider } from "../shared/theme";

const CLASSIC_TOURNAMENT = getThemePreset("classic-tournament").theme;

/**
 * Builds a board inside a real `ThemeProvider` (TY741), for `render` or `rerender`.
 *
 * @param props - The board's props.
 * @param theme - The theme to wear; Classic Tournament by default.
 * @returns The element tree.
 */
export function boardElement(
  props: BoardProps,
  theme: ThemeV1 = CLASSIC_TOURNAMENT,
): ReactElement {
  return createElement(ThemeProvider, { theme, children: createElement(Board, props) });
}

/**
 * Renders a board inside a real `ThemeProvider`.
 *
 * @param props - The board's props.
 * @param theme - The theme to wear; Classic Tournament by default.
 * @returns Testing Library's render result.
 */
export function renderBoard(props: BoardProps, theme?: ThemeV1): RenderResult {
  return render(boardElement(props, theme));
}
