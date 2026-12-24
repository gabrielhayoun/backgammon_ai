import type { HexColor } from "./hex-color";

// WCAG 2.x relative luminance:
// https://www.w3.org/TR/WCAG22/#dfn-relative-luminance
const CHANNEL_MAX = 255;
const LINEAR_KNEE = 0.04045;
const LINEAR_SLOPE = 12.92;
const GAMMA_OFFSET = 0.055;
const GAMMA_SCALE = 1.055;
const GAMMA = 2.4;
const RED_WEIGHT = 0.2126;
const GREEN_WEIGHT = 0.7152;
const BLUE_WEIGHT = 0.0722;
// The flare term WCAG adds to both luminances of a contrast ratio.
const FLARE = 0.05;

const RED_DIGITS = 1;
const GREEN_DIGITS = 3;
const BLUE_DIGITS = 5;
const HEX_RADIX = 16;

function channel(color: HexColor, start: number): number {
  return Number.parseInt(color.slice(start, start + 2), HEX_RADIX) / CHANNEL_MAX;
}

function linearise(value: number): number {
  return value <= LINEAR_KNEE
    ? value / LINEAR_SLOPE
    : ((value + GAMMA_OFFSET) / GAMMA_SCALE) ** GAMMA;
}

/**
 * Computes a colour's relative luminance as WCAG 2.x defines it: the sRGB channels are
 * linearised, then weighted by how bright each one looks.
 *
 * @param color - Any theme colour.
 * @returns A number from 0 (black) to 1 (white).
 */
export function relativeLuminance(color: HexColor): number {
  return (
    RED_WEIGHT * linearise(channel(color, RED_DIGITS)) +
    GREEN_WEIGHT * linearise(channel(color, GREEN_DIGITS)) +
    BLUE_WEIGHT * linearise(channel(color, BLUE_DIGITS))
  );
}

/**
 * Computes the WCAG 2.x contrast ratio between two colours. The result is not rounded:
 * WCAG compares the exact ratio with its thresholds, so 4.499 fails a 4.5:1 minimum.
 *
 * @param first - One colour.
 * @param second - The other colour; the order does not matter.
 * @returns A ratio from 1 (identical luminance) to 21 (black and white).
 */
export function contrastRatio(first: HexColor, second: HexColor): number {
  const a = relativeLuminance(first);
  const b = relativeLuminance(second);
  return (Math.max(a, b) + FLARE) / (Math.min(a, b) + FLARE);
}
