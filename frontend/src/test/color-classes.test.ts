import { describe, expect, it } from "vitest";

import { colorClassIssues } from "./color-classes";

describe("colorClassIssues", () => {
  it.each([
    "fill-points-odd",
    "stroke-checkers-white-edge",
    "focus-visible:outline-ui-focus",
    "bg-ui-surface",
    "text-ui-text-muted",
    "border-ui-border",
  ])("accepts the token colour %s", (className) => {
    expect(colorClassIssues(className)).toEqual([]);
  });

  it.each([
    "outline-3",
    "-outline-offset-3",
    "focus-visible:-outline-offset-3",
    "focus-visible:outline-solid",
    "focus-visible:ring-inset",
    "ring-5",
    "text-center",
    "text-sm",
    "border-2",
    "absolute",
    "text-[length:clamp(2rem,6vw,3.5rem)]",
  ])("accepts %s, which is not a colour", (className) => {
    expect(colorClassIssues(className)).toEqual([]);
  });

  it.each(["fill-red-500", "stroke-points-od", "bg-[#ffffff]", "text-white"])(
    "rejects %s, which is not the colour of a theme token",
    (className) => {
      expect(colorClassIssues(className)).toEqual([
        `${className} is not the colour of a theme token`,
      ]);
    },
  );
});
