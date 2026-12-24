import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  type BoardFixture,
  BoardGeometry,
  centerOf,
  type Orientation,
  type Side,
  SIDES,
} from "../../domain/board";
import { THEME_PRESETS } from "../../domain/theme";
import { BOARD_FIXTURES } from "../../test/fixtures/board-fixtures";
import { GOLDEN_FIXTURES } from "../../test/fixtures/golden-fixtures";
import { roundVec } from "../../test/geometry";
import { renderBoard } from "../../test/render-board";

const ALL_ORIENTATIONS: readonly Orientation[] = [
  { viewer: "white", homeSide: "right" },
  { viewer: "white", homeSide: "left" },
  { viewer: "black", homeSide: "right" },
  { viewer: "black", homeSide: "left" },
];
const TWO_ORIENTATIONS: readonly Orientation[] = [
  { viewer: "white", homeSide: "right" },
  { viewer: "black", homeSide: "left" },
];
const SIDE_NAMES: Readonly<Record<Side, string>> = { white: "White", black: "Black" };

const cases = [
  ...BOARD_FIXTURES.flatMap((fixture) =>
    ALL_ORIENTATIONS.map((orientation) => ({ set: "stand-in", fixture, orientation })),
  ),
  ...GOLDEN_FIXTURES.flatMap((fixture) =>
    TWO_ORIENTATIONS.map((orientation) => ({ set: "golden", fixture, orientation })),
  ),
].map((entry, index) => {
  // The presets take turns, so every preset draws some of the fixtures.
  const preset = THEME_PRESETS[index % THEME_PRESETS.length] ?? THEME_PRESETS[0];
  return [
    entry.set,
    entry.fixture.id,
    entry.orientation.viewer,
    entry.orientation.homeSide,
    preset?.theme.name ?? "",
    { ...entry, preset },
  ] as const;
});

/** Adds up the checkers the buttons' names give each side, from the names alone. */
function checkersNamed(names: readonly string[]): Readonly<Record<Side, number>> {
  const total = { white: 0, black: 0 };
  for (const name of names) {
    for (const side of SIDES) {
      const onPlace = new RegExp(`(\\d+) ${SIDE_NAMES[side]} checkers?`).exec(name);
      const borneOff = new RegExp(`^${SIDE_NAMES[side]}'s tray: (\\d+)`).exec(name);
      total[side] += Number(onPlace?.[1] ?? borneOff?.[1] ?? 0);
    }
  }
  return total;
}

function checkersIn(fixture: BoardFixture, side: Side): number {
  return fixture.position[side].reduce((sum, count) => sum + count, 0);
}

describe("every board fixture, rendered", () => {
  it.each(cases)(
    "%s %s with %s at the bottom, home on the %s, in %s",
    (_set, _id, _viewer, _homeSide, _preset, { fixture, orientation, preset }) => {
      renderBoard(
        { view: fixture, viewer: orientation.viewer, homeSide: orientation.homeSide },
        preset?.theme,
      );
      const board = screen.getByRole("group", { name: "Backgammon board" });
      const names: string[] = [];
      const buttons = within(board).getAllByRole("button", {
        name: (name) => {
          names.push(name);
          return true;
        },
      });
      const geometry = new BoardGeometry(1, orientation);
      const placed = geometry.layoutCheckers(fixture.position);
      const drawn = [
        ...screen.getByTestId("board-drawing").querySelectorAll("[data-checker]"),
      ];

      expect(buttons).toHaveLength(27);
      expect(new Set(names).size).toBe(27);
      expect(checkersNamed(names)).toEqual({
        white: checkersIn(fixture, "white"),
        black: checkersIn(fixture, "black"),
      });
      expect(drawn.map((part) => part.getAttribute("data-checker"))).toEqual(
        placed.map((checker) => checker.id),
      );
      expect(
        drawn.map((part) => {
          const shape = part.firstElementChild;
          return shape?.tagName === "circle"
            ? roundVec({
                x: Number(shape.getAttribute("cx")),
                y: Number(shape.getAttribute("cy")),
              })
            : "slab";
        }),
      ).toEqual(
        placed.map((checker) =>
          checker.place.kind === "off" ? "slab" : roundVec(centerOf(checker.rect)),
        ),
      );
      if (fixture.dice.kind === "rolled") {
        const [first, second] = fixture.dice.values;
        expect(
          within(board).getByRole("img", {
            name: `${SIDE_NAMES[fixture.dice.roller]}'s dice: ${String(first)} and ${String(second)}`,
          }),
        ).toBeInTheDocument();
      }
      expect(
        within(board).getByRole("img", { name: /^Doubling cube: / }),
      ).toBeInTheDocument();
    },
  );
});
