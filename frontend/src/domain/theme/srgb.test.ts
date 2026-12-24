import fc from "fast-check";
import { describe, expect, it } from "vitest";

import { hexColorArb } from "../../test/arbitraries/theme";
import { relativeLuminance } from "./contrast";
import { toHexColor } from "./hex-color";
import { fromLinearChannels, toLinearChannels } from "./srgb";

describe("toLinearChannels", () => {
  it("maps black and white to 0 and 1", () => {
    expect(toLinearChannels(toHexColor("#000000"))).toEqual([0, 0, 0]);
    expect(toLinearChannels(toHexColor("#ffffff"))).toEqual([1, 1, 1]);
  });

  it("undoes the sRGB gamma: mid grey is about a fifth of white's light", () => {
    const [red, green, blue] = toLinearChannels(toHexColor("#808080"));

    expect(red).toBeCloseTo(0.2159, 4);
    expect(green).toBe(red);
    expect(blue).toBe(red);
  });

  it("uses the linear segment near black", () => {
    const [red] = toLinearChannels(toHexColor("#0a0000"));

    expect(red).toBeCloseTo(10 / 255 / 12.92, 8);
  });

  it("reads each channel from its own digits", () => {
    const [red, green, blue] = toLinearChannels(toHexColor("#ff8000"));

    expect(red).toBe(1);
    expect(green).toBeCloseTo(0.2159, 3);
    expect(blue).toBe(0);
  });

  it("gives the WCAG relative luminance when weighted", () => {
    const [red, green, blue] = toLinearChannels(toHexColor("#3a7d52"));

    expect(0.2126 * red + 0.7152 * green + 0.0722 * blue).toBe(
      relativeLuminance(toHexColor("#3a7d52")),
    );
  });
});

describe("fromLinearChannels", () => {
  it("writes lower-case hex", () => {
    expect(fromLinearChannels([1, 0.2159, 0])).toBe("#ff8000");
  });

  it("clamps what falls outside the gamut", () => {
    expect(fromLinearChannels([1.4, -0.2, 0.25])).toBe("#ff0089");
  });

  it("round-trips every colour", () => {
    fc.assert(
      fc.property(hexColorArb, (color) => {
        expect(fromLinearChannels(toLinearChannels(color))).toBe(color);
      }),
    );
  });
});
