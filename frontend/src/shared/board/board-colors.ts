import type { Side } from "../../domain/board";

/**
 * The board's colours, as Tailwind colours of theme tokens (ADR-008), which read the
 * `--theme-*` variables of the nearest `ThemeProvider`. Every class is written out in
 * full so that Tailwind finds it in the sources; `board-colors.test.ts` checks each one
 * against the token list.
 */
export const BOARD_COLORS = Object.freeze({
  frame: "fill-board-frame",
  bed: "fill-board-bed",
  bar: "fill-board-bar",
  /** The trays and the cube rail share a colour. */
  tray: "fill-board-tray",
  oddPoint: "fill-points-odd",
  evenPoint: "fill-points-even",
  highlight: "stroke-board-highlight",
  /** The count on a tall stack sits on a UI surface, whose text contrast every preset meets. */
  countFill: "fill-ui-surface",
  countRim: "stroke-ui-text",
  countText: "fill-ui-text",
  cubeFace: "fill-cube-face",
  cubeEdge: "stroke-cube-edge",
  cubeText: "fill-cube-text",
  /**
   * The focus indicator is two-tone: an outline in the focus colour over a band of the
   * surface colour. Every preset keeps those two 3:1 apart, so one of them stands out on
   * any part of the board, the bar, the trays and the frame included.
   */
  focusRing: "focus-visible:outline-ui-focus",
  focusBand: "focus-visible:ring-ui-surface",
});

/** The classes of one side's checkers. */
export interface CheckerColors {
  readonly fill: string;
  readonly rim: string;
  /** For filled markers: the dot and the diamond. */
  readonly markerFill: string;
  /** For drawn markers: the ring and the cross. */
  readonly markerStroke: string;
}

/** Each side's checker colours. */
export const CHECKER_COLORS: Readonly<Record<Side, CheckerColors>> = Object.freeze({
  white: Object.freeze({
    fill: "fill-checkers-white-fill",
    rim: "stroke-checkers-white-edge",
    markerFill: "fill-checkers-white-marker-color",
    markerStroke: "stroke-checkers-white-marker-color",
  }),
  black: Object.freeze({
    fill: "fill-checkers-black-fill",
    rim: "stroke-checkers-black-edge",
    markerFill: "fill-checkers-black-marker-color",
    markerStroke: "stroke-checkers-black-marker-color",
  }),
});

/** The classes of one side's dice. */
export interface DieColors {
  readonly face: string;
  readonly edge: string;
  readonly pip: string;
}

/** Each side's dice colours. */
export const DIE_COLORS: Readonly<Record<Side, DieColors>> = Object.freeze({
  white: Object.freeze({
    face: "fill-dice-white-face",
    edge: "stroke-dice-white-edge",
    pip: "fill-dice-white-pip",
  }),
  black: Object.freeze({
    face: "fill-dice-black-face",
    edge: "stroke-dice-black-edge",
    pip: "fill-dice-black-pip",
  }),
});
