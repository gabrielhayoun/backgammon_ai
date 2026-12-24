import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import {
  type BoardFixture,
  BoardGeometry,
  centerOf,
  type Orientation,
  POINT_NUMBERS,
  toPointNumber,
  type Vec2,
} from "../../domain/board";
import { getThemePreset, parseThemeOrThrow } from "../../domain/theme";
import { buildThemeInput } from "../../test/builders/theme";
import { colorClassIssues } from "../../test/color-classes";
import { boardFixture } from "../../test/fixtures/board-fixtures";
import { roundVec } from "../../test/geometry";
import { boardElement, renderBoard } from "../../test/render-board";
import { Board } from "./Board";

// The drawing is hidden from assistive technology and has no role or name, so these tests
// find it by its test id and inspect its shapes against the geometry (TY740's exception).
// Roles, names and focus are tested through the overlay in Board.test.tsx.

const WHITE_HOME_RIGHT: Orientation = { viewer: "white", homeSide: "right" };
const ORIENTATIONS: readonly Orientation[] = [
  WHITE_HOME_RIGHT,
  { viewer: "white", homeSide: "left" },
  { viewer: "black", homeSide: "right" },
  { viewer: "black", homeSide: "left" },
];
const FIXTURE_IDS = [
  "opening",
  "bear-off",
  "on-the-bar",
  "tall-stack",
  "all-borne-off",
];
const COLOUR_ATTRIBUTES = ["fill", "stroke", "color", "stop-color", "flood-color"];
const COLOUR_IN_STYLE = /#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|oklch|color)\(|var\(--/i;

function drawing(): Element {
  return screen.getByTestId("board-drawing");
}

function partsOf(selector: string): readonly Element[] {
  return [...drawing().querySelectorAll(selector)];
}

function numberAttribute(element: Element | null, name: string): number {
  const value = element?.getAttribute(name);
  if (value === null || value === undefined) {
    throw new Error(`The drawn shape has no ${name}.`);
  }
  return Number(value);
}

/** The centre of a drawn part: its first shape, a circle or a rectangle. */
function drawnCenter(part: Element): Vec2 {
  const shape = part.firstElementChild;
  if (shape?.tagName === "circle") {
    return { x: numberAttribute(shape, "cx"), y: numberAttribute(shape, "cy") };
  }
  return {
    x: numberAttribute(shape, "x") + numberAttribute(shape, "width") / 2,
    y: numberAttribute(shape, "y") + numberAttribute(shape, "height") / 2,
  };
}

function renderFixture(fixture: BoardFixture, orientation: Orientation) {
  return renderBoard({
    view: fixture,
    viewer: orientation.viewer,
    homeSide: orientation.homeSide,
  });
}

function checkerCenter(fixture: BoardFixture, id: string): Vec2 {
  const checker = new BoardGeometry(1, WHITE_HOME_RIGHT)
    .layoutCheckers(fixture.position)
    .find((candidate) => candidate.id === id);
  if (checker === undefined) {
    throw new Error(`${fixture.id} has no checker ${id}.`);
  }
  return roundVec(centerOf(checker.rect));
}

const orientationCases = ORIENTATIONS.map(
  (orientation) => [orientation.viewer, orientation.homeSide, orientation] as const,
);

describe("the board's drawing", () => {
  it("is hidden from assistive technology and holds nothing focusable", () => {
    renderBoard({ view: boardFixture("opening"), viewer: "white" });

    expect(drawing()).toHaveAttribute("aria-hidden", "true");
    expect(
      drawing().querySelectorAll("a, button, input, select, textarea, [tabindex]"),
    ).toHaveLength(0);
  });

  it("measures the board in checker diameters", () => {
    renderBoard({ view: boardFixture("opening"), viewer: "white" });
    const geometry = new BoardGeometry(1, WHITE_HOME_RIGHT);

    expect(drawing()).toHaveAttribute(
      "viewBox",
      `0 0 ${String(geometry.width)} ${String(geometry.height)}`,
    );
  });

  it.each(
    FIXTURE_IDS.flatMap((id) =>
      orientationCases.map((entry) => [id, ...entry] as const),
    ),
  )(
    "draws every checker of %s once, by id, where the geometry puts it (%s at the bottom, home %s)",
    (id, _viewer, _homeSide, orientation) => {
      const fixture = boardFixture(id);
      renderFixture(fixture, orientation);
      const expected = new BoardGeometry(1, orientation).layoutCheckers(
        fixture.position,
      );
      const drawn = partsOf("[data-checker]");

      expect(drawn.map((part) => part.getAttribute("data-checker"))).toEqual(
        expected.map((checker) => checker.id),
      );
      expect(drawn.map((part) => roundVec(drawnCenter(part)))).toEqual(
        expected.map((checker) => roundVec(centerOf(checker.rect))),
      );
    },
  );

  it("draws borne-off checkers as slabs and the others as discs", () => {
    // White has borne off 6 checkers and Black 3; their ids have pip number 0.
    renderBoard({ view: boardFixture("bear-off"), viewer: "white" });
    const shapes = partsOf("[data-checker]").map((part) => ({
      off: /^(?:white|black)-0-/.test(part.getAttribute("data-checker") ?? ""),
      tag: part.firstElementChild?.tagName,
    }));

    expect(shapes.filter(({ off }) => off).map(({ tag }) => tag)).toEqual(
      Array.from({ length: 9 }, () => "rect"),
    );
    expect(new Set(shapes.filter(({ off }) => !off).map(({ tag }) => tag))).toEqual(
      new Set(["circle"]),
    );
  });

  it.each(orientationCases)(
    "draws the points as the geometry's triangles, odd and even from the viewer (%s, home %s)",
    (_viewer, _homeSide, orientation) => {
      renderFixture(boardFixture("opening"), orientation);
      const geometry = new BoardGeometry(1, orientation);
      const points = partsOf("[data-point]");

      expect(points.map((point) => Number(point.getAttribute("data-point")))).toEqual(
        POINT_NUMBERS,
      );
      points.forEach((polygon, index) => {
        const point = toPointNumber(index + 1);
        const corners = geometry
          .pointTriangle(point)
          .map(({ x, y }) => `${String(x)},${String(y)}`)
          .join(" ");
        expect(polygon).toHaveAttribute("points", corners);
        expect(polygon).toHaveClass(
          point % 2 === 1 ? "fill-points-odd" : "fill-points-even",
        );
      });
    },
  );

  it("counts the checkers of each stack taller than its place holds, on its top checker", () => {
    const fixture = boardFixture("tall-stack");
    renderBoard({ view: fixture, viewer: "white" });
    const counts = partsOf("[data-count]");

    expect(counts.map((count) => count.textContent)).toEqual(["11", "7"]);
    expect(counts.map((count) => roundVec(drawnCenter(count)))).toEqual([
      checkerCenter(fixture, "white-6-10"),
      checkerCenter(fixture, "black-13-6"),
    ]);
  });

  it("counts no stack of fifteen slabs in a tray", () => {
    renderBoard({ view: boardFixture("all-borne-off"), viewer: "white" });

    expect(partsOf("[data-count]")).toHaveLength(0);
  });

  it("outlines each highlighted target once, and nothing else", () => {
    renderBoard({
      view: boardFixture("opening"),
      viewer: "white",
      highlights: [
        { kind: "off", side: "white" },
        { kind: "point", point: toPointNumber(7) },
        { kind: "off", side: "white" },
      ],
    });

    expect(
      partsOf("[data-highlight]").map((part) => part.getAttribute("data-highlight")),
    ).toEqual(["point-7", "off-white"]);
    expect(partsOf("[data-highlight]")[0]).toHaveAttribute("fill", "none");
  });

  it("draws the roller's two dice with their pips, around the geometry's anchor", () => {
    renderBoard({ view: boardFixture("bear-off"), viewer: "white" });
    const dice = partsOf("[data-die]");
    const anchor = new BoardGeometry(1, WHITE_HOME_RIGHT).diceAnchor("white");
    const centers = dice.map(drawnCenter);

    expect(dice.map((die) => die.getAttribute("data-die"))).toEqual(["6", "4"]);
    expect(dice.map((die) => die.querySelectorAll("circle").length)).toEqual([6, 4]);
    expect(
      roundVec({
        x: ((centers[0]?.x ?? 0) + (centers[1]?.x ?? 0)) / 2,
        y: centers[0]?.y ?? 0,
      }),
    ).toEqual(roundVec(anchor));
  });

  it("draws no dice when none are on the board", () => {
    renderBoard({ view: boardFixture("opening"), viewer: "white" });

    expect(partsOf("[data-die]")).toHaveLength(0);
  });

  it.each<[string, string, string]>([
    ["opening", "center", "64"],
    ["bear-off", "black", "2"],
    ["on-the-bar", "white", "2"],
    ["all-borne-off", "black", "4"],
  ])(
    "draws the cube of %s on its rail, at its owner's end (%s), showing %s",
    (id, owner, face) => {
      const fixture = boardFixture(id);
      renderBoard({ view: fixture, viewer: "white" });
      const [cube] = partsOf("[data-cube]");
      const anchor = new BoardGeometry(1, WHITE_HOME_RIGHT).cubeAnchor(
        fixture.cube.owner,
      );

      expect(cube).toHaveAttribute("data-cube", owner);
      expect(cube?.textContent).toBe(face);
      expect(cube === undefined ? undefined : roundVec(drawnCenter(cube))).toEqual(
        roundVec(anchor),
      );
    },
  );

  it("draws each side's marker from the theme, on discs only", () => {
    renderBoard(
      { view: boardFixture("all-borne-off"), viewer: "white" },
      getThemePreset("colour-blind-safe").theme,
    );

    expect(partsOf('[data-marker="dot"]')).toHaveLength(0);
    expect(partsOf('[data-marker="cross"]')).toHaveLength(15);
  });

  it("draws a marker on every disc of a side that has one", () => {
    renderBoard(
      { view: boardFixture("opening"), viewer: "white" },
      getThemePreset("colour-blind-safe").theme,
    );

    expect(partsOf('[data-checker^="white-"] [data-marker="dot"]')).toHaveLength(15);
    expect(partsOf('[data-checker^="black-"] [data-marker="cross"]')).toHaveLength(15);
  });

  it("draws no marker when the theme has none", () => {
    renderBoard({ view: boardFixture("opening"), viewer: "white" });

    expect(partsOf("[data-marker]")).toHaveLength(0);
  });

  it("draws the ring and the diamond markers too", () => {
    const input = buildThemeInput();
    const theme = parseThemeOrThrow(
      {
        ...input,
        checkers: {
          white: {
            ...input.checkers.white,
            marker: { shape: "ring", color: "#222222" },
          },
          black: {
            ...input.checkers.black,
            marker: { shape: "diamond", color: "#e5e5e5" },
          },
        },
      },
      "a test theme with ring and diamond markers",
    );
    renderBoard({ view: boardFixture("opening"), viewer: "white" }, theme);

    expect(partsOf('[data-checker^="white-"] [data-marker="ring"]')).toHaveLength(15);
    expect(partsOf('[data-checker^="black-"] [data-marker="diamond"]')).toHaveLength(
      15,
    );
  });

  it.each(["classic-tournament", "colour-blind-safe"] as const)(
    "paints only with theme tokens (%s)",
    (presetId) => {
      const { container } = renderBoard(
        {
          view: boardFixture("tall-stack"),
          viewer: "white",
          highlights: [{ kind: "bar" }],
        },
        getThemePreset(presetId).theme,
      );
      const board = screen.getByRole("group", { name: "Backgammon board" });
      const elements = [board, ...board.querySelectorAll("*")];

      expect(container.contains(board)).toBe(true);
      expect(
        elements.flatMap((element) =>
          (element.getAttribute("class") ?? "")
            .split(/\s+/)
            .filter((name) => name !== "")
            .flatMap(colorClassIssues),
        ),
      ).toEqual([]);
      expect(
        elements.flatMap((element) =>
          COLOUR_ATTRIBUTES.filter((name) => {
            const value = element.getAttribute(name);
            return value !== null && value !== "none";
          }),
        ),
      ).toEqual([]);
      expect(
        elements.filter((element) =>
          COLOUR_IN_STYLE.test(element.getAttribute("style") ?? ""),
        ),
      ).toEqual([]);
    },
  );

  it("redraws only what changed when only the highlights change", () => {
    const { rerender } = renderBoard({
      view: boardFixture("opening"),
      viewer: "white",
      highlights: [{ kind: "point", point: toPointNumber(7) }],
    });
    const checkersBefore = partsOf("[data-checker]");

    rerender(
      boardElement({
        view: boardFixture("opening"),
        viewer: "white",
        highlights: [{ kind: "point", point: toPointNumber(9) }],
      }),
    );

    expect(
      partsOf("[data-highlight]").map((part) => part.getAttribute("data-highlight")),
    ).toEqual(["point-9"]);
    // The checkers keep their elements: their ids did not change (TY707).
    expect(
      partsOf("[data-checker]").every((part, index) => part === checkersBefore[index]),
    ).toBe(true);
  });

  it("mirrors the drawing in place when only the home side changes", () => {
    const fixture = boardFixture("bear-off");
    const { rerender } = renderBoard({ view: fixture, viewer: "white" });

    rerender(boardElement({ view: fixture, viewer: "white", homeSide: "left" }));
    const geometry = new BoardGeometry(1, { viewer: "white", homeSide: "left" });

    expect(
      partsOf("[data-checker]").map((part) => roundVec(drawnCenter(part))),
    ).toEqual(
      geometry
        .layoutCheckers(fixture.position)
        .map((checker) => roundVec(centerOf(checker.rect))),
    );
    const [cube] = partsOf("[data-cube]");
    expect(cube === undefined ? undefined : roundVec(drawnCenter(cube))).toEqual(
      roundVec(geometry.cubeAnchor("black")),
    );
  });

  it("draws the same board again when its parent re-renders with the same props", () => {
    const props = { view: boardFixture("tall-stack"), viewer: "white" } as const;
    const { rerender } = renderBoard(props);
    const before = drawing().innerHTML;

    rerender(boardElement(props));

    expect(drawing().innerHTML).toBe(before);
  });

  it("needs a ThemeProvider, for the marker shapes", () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => undefined);

    expect(() =>
      render(<Board view={boardFixture("opening")} viewer="white" />),
    ).toThrow("useTheme() needs a ThemeProvider above it.");
    consoleError.mockRestore();
  });
});
