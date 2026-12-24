import { describe, expect, it } from "vitest";

import { contrastRatio, relativeLuminance } from "./contrast";
import { toHexColor } from "./hex-color";

const BLACK = toHexColor("#000000");
const WHITE = toHexColor("#ffffff");

describe("relativeLuminance", () => {
  it.each([
    ["#000000", 0],
    ["#ffffff", 1],
    ["#ff0000", 0.2126],
    ["#00ff00", 0.7152],
    ["#0000ff", 0.0722],
    ["#808080", 0.21586],
    // 10 / 255 is below the 0.04045 knee, so the channel is divided by 12.92.
    ["#0a0a0a", 0.003035],
  ])("gives %s a luminance of %f", (color, expected) => {
    expect(relativeLuminance(toHexColor(color))).toBeCloseTo(expected, 5);
  });
});

describe("contrastRatio", () => {
  it("is 21 for black on white, the largest possible ratio", () => {
    expect(contrastRatio(BLACK, WHITE)).toBe(21);
  });

  it("is 1 for a colour on itself", () => {
    const teal = toHexColor("#008080");

    expect(contrastRatio(teal, teal)).toBe(1);
  });

  it("matches the WCAG example of #777777 on white, just under 4.5", () => {
    const ratio = contrastRatio(toHexColor("#777777"), WHITE);

    expect(ratio).toBeCloseTo(4.478, 3);
    expect(ratio).toBeLessThan(4.5);
  });

  it("does not depend on which colour is the foreground", () => {
    const navy = toHexColor("#1a2240");
    const amber = toHexColor("#b45309");

    expect(contrastRatio(navy, amber)).toBe(contrastRatio(amber, navy));
  });
});
