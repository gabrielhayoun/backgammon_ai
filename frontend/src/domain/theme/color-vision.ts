import { relativeLuminance } from "./contrast";
import type { HexColor } from "./hex-color";
import { fromLinearChannels, type LinearChannels, toLinearChannels } from "./srgb";
import { setJsonField, themeToJson } from "./theme-paths";
import { parseThemeOrThrow, type ThemeBackground, type ThemeV1 } from "./theme-schema";
import { COLOR_TOKENS } from "./theme-tokens";

/**
 * The ways of seeing the theme editor's preview can simulate: the three dichromacies
 * (no working red, green or blue cones) and greyscale (no colour at all).
 */
export const COLOR_VISIONS = Object.freeze([
  "protanopia",
  "deuteranopia",
  "tritanopia",
  "greyscale",
] as const);

/** A way of seeing colour: `protanopia`, `deuteranopia`, `tritanopia` or `greyscale`. */
export type ColorVision = (typeof COLOR_VISIONS)[number];

type Row = readonly [number, number, number];
type Matrix = readonly [Row, Row, Row];

// Machado, Oliveira and Fernandes, "A Physiologically-based Model for Simulation of
// Color Vision Deficiency", IEEE TVCG 2009, severity 1.0 (a missing cone type). They act
// on linear light. Each row sums to 1, so white, black and every grey stay as they are.
const MATRICES: Readonly<Record<Exclude<ColorVision, "greyscale">, Matrix>> =
  Object.freeze({
    protanopia: [
      [0.152286, 1.052583, -0.204868],
      [0.114503, 0.786281, 0.099216],
      [-0.003882, -0.048116, 1.051998],
    ],
    deuteranopia: [
      [0.367322, 0.860646, -0.227968],
      [0.280085, 0.672501, 0.047413],
      [-0.01182, 0.04294, 0.968881],
    ],
    tritanopia: [
      [1.255528, -0.076749, -0.178779],
      [-0.078411, 0.930809, 0.147602],
      [0.004733, 0.691367, 0.3039],
    ],
  });

function multiply(matrix: Matrix, [red, green, blue]: LinearChannels): LinearChannels {
  const [first, second, third] = matrix;
  return [
    first[0] * red + first[1] * green + first[2] * blue,
    second[0] * red + second[1] * green + second[2] * blue,
    third[0] * red + third[1] * green + third[2] * blue,
  ];
}

/**
 * Shows a colour as someone with a colour-vision deficiency, or none of colour, sees it.
 * The result is an approximation of one common condition, not a verdict.
 *
 * @param color - Any theme colour.
 * @param vision - The way of seeing to simulate.
 * @returns The colour as seen, in lower-case hex; white, black and greys are unchanged.
 */
export function simulateColor(color: HexColor, vision: ColorVision): HexColor {
  if (vision === "greyscale") {
    const luminance = relativeLuminance(color);
    return fromLinearChannels([luminance, luminance, luminance]);
  }
  return fromLinearChannels(multiply(MATRICES[vision], toLinearChannels(color)));
}

function simulateBackground(
  background: ThemeBackground,
  simulate: (color: HexColor) => HexColor,
): ThemeBackground {
  switch (background.kind) {
    case "solid":
      return { ...background, color: simulate(background.color) };
    case "gradient":
      return { ...background, stops: background.stops.map(simulate) };
    case "pattern":
      return {
        ...background,
        color: simulate(background.color),
        ink: simulate(background.ink),
      };
    case "image":
      return { ...background, color: simulate(background.color) };
  }
}

/**
 * Re-colours a theme as it looks under a way of seeing: every colour token, and every
 * colour of the page background, goes through {@link simulateColor}. The name, the
 * marker shapes and the rest stay, so the same board draws the simulation (BG-43 Q002).
 *
 * @param theme - A parsed theme.
 * @param vision - The way of seeing to simulate.
 * @returns A new theme, valid like the one it comes from.
 */
export function simulateTheme(theme: ThemeV1, vision: ColorVision): ThemeV1 {
  const simulate = (color: HexColor): HexColor => simulateColor(color, vision);
  const tokensSimulated = COLOR_TOKENS.reduce(
    (json, token) =>
      setJsonField(json, token.id.split("."), simulate(token.read(theme))),
    themeToJson(theme),
  );
  return parseThemeOrThrow(
    setJsonField(
      tokensSimulated,
      ["background"],
      simulateBackground(theme.background, simulate),
    ),
    `the theme as seen with ${vision}`,
  );
}
