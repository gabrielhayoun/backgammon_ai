import type { HexColor } from "./hex-color";
import { toLinearChannels } from "./srgb";

// WCAG 2.x relative luminance:
// https://www.w3.org/TR/WCAG22/#dfn-relative-luminance
const RED_WEIGHT = 0.2126;
const GREEN_WEIGHT = 0.7152;
const BLUE_WEIGHT = 0.0722;
// The flare term WCAG adds to both luminances of a contrast ratio.
const FLARE = 0.05;

/**
 * Computes a colour's relative luminance as WCAG 2.x defines it: the sRGB channels are
 * linearised, then weighted by how bright each one looks.
 *
 * @param color - Any theme colour.
 * @returns A number from 0 (black) to 1 (white).
 */
export function relativeLuminance(color: HexColor): number {
  const [red, green, blue] = toLinearChannels(color);
  return RED_WEIGHT * red + GREEN_WEIGHT * green + BLUE_WEIGHT * blue;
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
