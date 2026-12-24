import { type HexColor, toHexColor } from "./hex-color";

// The sRGB transfer functions, as WCAG 2.x and the colour-vision simulation use them:
// https://www.w3.org/TR/WCAG22/#dfn-relative-luminance
const CHANNEL_MAX = 255;
const LINEAR_KNEE = 0.04045;
const ENCODED_KNEE = 0.0031308;
const LINEAR_SLOPE = 12.92;
const GAMMA_OFFSET = 0.055;
const GAMMA_SCALE = 1.055;
const GAMMA = 2.4;

const RED_DIGITS = 1;
const GREEN_DIGITS = 3;
const BLUE_DIGITS = 5;
const HEX_RADIX = 16;
const HEX_WIDTH = 2;

/** A colour as three channels of linear light, each from 0 to 1: red, green, blue. */
export type LinearChannels = readonly [number, number, number];

function channel(color: HexColor, start: number): number {
  return Number.parseInt(color.slice(start, start + 2), HEX_RADIX) / CHANNEL_MAX;
}

function linearise(value: number): number {
  return value <= LINEAR_KNEE
    ? value / LINEAR_SLOPE
    : ((value + GAMMA_OFFSET) / GAMMA_SCALE) ** GAMMA;
}

function encode(linear: number): number {
  const clamped = Math.min(1, Math.max(0, linear));
  return clamped <= ENCODED_KNEE
    ? clamped * LINEAR_SLOPE
    : GAMMA_SCALE * clamped ** (1 / GAMMA) - GAMMA_OFFSET;
}

function hexByte(encoded: number): string {
  return Math.round(encoded * CHANNEL_MAX)
    .toString(HEX_RADIX)
    .padStart(HEX_WIDTH, "0");
}

/**
 * Undoes the sRGB gamma of a colour's channels.
 *
 * @param color - Any theme colour.
 * @returns Its red, green and blue as linear light, each from 0 to 1.
 */
export function toLinearChannels(color: HexColor): LinearChannels {
  return [
    linearise(channel(color, RED_DIGITS)),
    linearise(channel(color, GREEN_DIGITS)),
    linearise(channel(color, BLUE_DIGITS)),
  ];
}

/**
 * Applies the sRGB gamma to three channels of linear light and writes the colour. A
 * channel outside 0 to 1, which a colour transform can produce, is clamped first.
 *
 * @param channels - Red, green and blue as linear light.
 * @returns The colour, in lower-case hex.
 */
export function fromLinearChannels(channels: LinearChannels): HexColor {
  const [red, green, blue] = channels;
  return toHexColor(
    `#${hexByte(encode(red))}${hexByte(encode(green))}${hexByte(encode(blue))}`,
  );
}
