import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import {
  BOARD_TARGETS,
  type BoardFixture,
  BoardGeometry,
  type BoardTarget,
  type Orientation,
  targetRect,
  toPointNumber,
} from "../../domain/board";
import { boardFixture } from "../../test/fixtures/board-fixtures";
import { boardElement, renderBoard } from "../../test/render-board";
import { BOARD_KEYBOARD_HINT } from "./board-keyboard";

const BOARD_NAME = "Backgammon board";
/** Inline styles keep six significant digits: a few thousandths of a percent. */
const PERCENT_DIGITS = 3;

function board(name = BOARD_NAME): HTMLElement {
  return screen.getByRole("group", { name });
}

function buttons(name = BOARD_NAME): readonly HTMLElement[] {
  return within(board(name)).getAllByRole("button");
}

function button(name: string | RegExp, boardName = BOARD_NAME): HTMLElement {
  return within(board(boardName)).getByRole("button", { name });
}

function point(value: number): BoardTarget {
  return { kind: "point", point: toPointNumber(value) };
}

/** The opening position's names with White at the bottom, points 1 to 24. */
const OPENING_POINTS_FOR_WHITE = new Map<number, string>([
  [1, "2 Black checkers"],
  [6, "5 White checkers"],
  [8, "3 White checkers"],
  [12, "5 Black checkers"],
  [13, "5 White checkers"],
  [17, "3 Black checkers"],
  [19, "5 Black checkers"],
  [24, "2 White checkers"],
]);

function renderOpening(orientation: Partial<Orientation> = {}) {
  return renderBoard({
    view: boardFixture("opening"),
    viewer: orientation.viewer ?? "white",
    homeSide: orientation.homeSide ?? "right",
  });
}

describe("the board's group", () => {
  it("is named after the board and described by the keyboard hint", () => {
    renderOpening();

    expect(
      screen.getByRole("group", { name: BOARD_NAME, description: BOARD_KEYBOARD_HINT }),
    ).toBeInTheDocument();
  });

  it("takes the name its page gives it", () => {
    renderBoard({ view: boardFixture("opening"), viewer: "white", label: "Opening" });

    expect(screen.getByRole("group", { name: "Opening" })).toBeInTheDocument();
  });
});

describe("the board's overlay buttons", () => {
  it("are 27, in the order of the points, then the bar and the trays", () => {
    renderOpening();

    const expected = [
      ...Array.from(
        { length: 24 },
        (_, index) =>
          `Point ${String(index + 1)}: ${OPENING_POINTS_FOR_WHITE.get(index + 1) ?? "empty"}`,
      ),
      "Bar: empty",
      "White's tray: empty",
      "Black's tray: empty",
    ];
    expect(buttons()).toHaveLength(27);
    buttons().forEach((element, index) => {
      expect(element).toHaveAccessibleName(expected[index]);
    });
  });

  it.each<[string, string]>([
    ["on-the-bar", "Bar: 2 White checkers and 1 Black checker"],
    ["tall-stack", "Point 6: 11 White checkers"],
    ["tall-stack", "Point 12: 7 Black checkers"],
    ["bear-off", "White's tray: 6 checkers borne off"],
    ["bear-off", "Black's tray: 3 checkers borne off"],
    ["all-borne-off", "White's tray: 15 checkers borne off"],
    ["all-borne-off", "Black's tray: empty"],
  ])("name what %s holds: %s", (id, name) => {
    renderBoard({ view: boardFixture(id), viewer: "white" });

    expect(button(name)).toBeInTheDocument();
  });

  it.each<[string]>([
    ["Point 6: 5 Black checkers"],
    ["Point 19: 5 White checkers"],
    ["Point 1: 2 White checkers"],
    ["Point 12: 5 White checkers"],
  ])("count from Black's side when Black is at the bottom: %s", (name) => {
    renderOpening({ viewer: "black" });

    expect(button(name)).toBeInTheDocument();
  });

  it("add the highlight to the names of highlighted targets only", () => {
    renderBoard({
      view: boardFixture("opening"),
      viewer: "white",
      highlights: [point(7), { kind: "off", side: "white" }],
    });

    expect(button("Point 7: empty, highlighted")).toBeInTheDocument();
    expect(button("White's tray: empty, highlighted")).toBeInTheDocument();
    expect(button("Point 8: 3 White checkers")).toBeInTheDocument();
    expect(
      within(board()).getAllByRole("button", { name: /highlighted/ }),
    ).toHaveLength(2);
  });

  it.each<[Orientation["viewer"], Orientation["homeSide"]]>([
    ["white", "right"],
    ["white", "left"],
    ["black", "right"],
    ["black", "left"],
  ])(
    "sit exactly over their targets (%s at the bottom, home %s)",
    (viewer, homeSide) => {
      renderOpening({ viewer, homeSide });
      const geometry = new BoardGeometry(1, { viewer, homeSide });
      const percent = (part: number, whole: number) => (part / whole) * 100;

      buttons().forEach((element, index) => {
        const target = BOARD_TARGETS[index];
        if (target === undefined) {
          throw new Error("More buttons than targets.");
        }
        const rect = targetRect(geometry, target);
        expect(Number.parseFloat(element.style.left)).toBeCloseTo(
          percent(rect.x, geometry.width),
          PERCENT_DIGITS,
        );
        expect(Number.parseFloat(element.style.top)).toBeCloseTo(
          percent(rect.y, geometry.height),
          PERCENT_DIGITS,
        );
        expect(Number.parseFloat(element.style.width)).toBeCloseTo(
          percent(rect.width, geometry.width),
          PERCENT_DIGITS,
        );
        expect(Number.parseFloat(element.style.height)).toBeCloseTo(
          percent(rect.height, geometry.height),
          PERCENT_DIGITS,
        );
      });
    },
  );
});

describe("the board's dice and cube", () => {
  it("name the dice and the cube, with the cube's true value", () => {
    renderBoard({ view: boardFixture("bear-off"), viewer: "white" });

    expect(
      screen.getByRole("img", { name: "White's dice: 6 and 4" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Doubling cube: 2, owned by Black" }),
    ).toBeInTheDocument();
  });

  it("name no dice when none are on the board, and a centred cube at 1", () => {
    renderOpening();

    expect(screen.queryByRole("img", { name: /dice/ })).not.toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Doubling cube: 1, in the middle" }),
    ).toBeInTheDocument();
  });
});

describe("keyboard focus on the board", () => {
  function renderBetweenButtons(fixture: BoardFixture, orientation?: Orientation) {
    return render(
      <>
        <button type="button">Before</button>
        {boardElement({
          view: fixture,
          viewer: orientation?.viewer ?? "white",
          homeSide: orientation?.homeSide ?? "right",
        })}
        <button type="button">After</button>
      </>,
    );
  }

  it("is one tab stop, entered at point 1", async () => {
    const user = userEvent.setup();
    renderBetweenButtons(boardFixture("opening"));

    await user.tab();
    await user.tab();
    expect(button(/^Point 1:/)).toHaveFocus();

    await user.tab();
    expect(screen.getByRole("button", { name: "After" })).toHaveFocus();

    await user.tab({ shift: true });
    expect(button(/^Point 1:/)).toHaveFocus();
  });

  it("follows the board's layout with the arrow keys, Home and End", async () => {
    const user = userEvent.setup();
    renderBetweenButtons(boardFixture("opening"));
    await user.tab();
    await user.tab();

    // Bottom row: 12 11 10 9 8 7 | bar | 6 5 4 3 2 1 | White's tray.
    // Top row:    13 14 15 16 17 18 | bar | 19 20 21 22 23 24 | Black's tray.
    for (const [key, name] of [
      ["{ArrowLeft}", "Point 2: empty"],
      ["{ArrowUp}", "Point 23: empty"],
      ["{ArrowRight}", "Point 24: 2 White checkers"],
      ["{ArrowRight}", "Black's tray: empty"],
      ["{ArrowDown}", "White's tray: empty"],
      ["{Home}", "Point 12: 5 Black checkers"],
      ["{End}", "White's tray: empty"],
    ] as const) {
      await user.keyboard(key);
      expect(button(name)).toHaveFocus();
    }
  });

  it("crosses the bar in the row it came from", async () => {
    const user = userEvent.setup();
    renderOpening();

    await user.click(button(/^Point 18:/));
    await user.keyboard("{ArrowRight}");
    expect(button("Bar: empty")).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(button(/^Point 19:/)).toHaveFocus();

    await user.click(button(/^Point 7:/));
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(button(/^Point 6:/)).toHaveFocus();
  });

  it("mirrors Left and Right when the home side is on the left", async () => {
    const user = userEvent.setup();
    renderOpening({ homeSide: "left" });

    await user.click(button(/^Point 1:/));
    await user.keyboard("{ArrowLeft}");
    expect(button("White's tray: empty")).toHaveFocus();
    await user.keyboard("{ArrowRight}{ArrowRight}");
    expect(button(/^Point 2:/)).toHaveFocus();
  });

  it("stays put at the end of a row, and leaves other keys alone", async () => {
    const user = userEvent.setup();
    renderOpening();

    await user.click(button(/^Point 12:/));
    await user.keyboard("{ArrowLeft}{ArrowDown}a");
    expect(button(/^Point 12:/)).toHaveFocus();
  });

  it("makes the button last focused the tab stop", async () => {
    const user = userEvent.setup();
    renderBetweenButtons(boardFixture("opening"));

    await user.click(button(/^Point 13:/));
    await user.tab();
    expect(screen.getByRole("button", { name: "After" })).toHaveFocus();
    await user.tab({ shift: true });
    expect(button(/^Point 13:/)).toHaveFocus();
    expect(buttons().filter((element) => element.tabIndex === 0)).toHaveLength(1);
  });

  it("keeps the focus on its target when the view and the orientation change", async () => {
    const user = userEvent.setup();
    const { rerender } = renderOpening();
    await user.click(button(/^Point 6:/));

    rerender(
      boardElement({
        view: boardFixture("tall-stack"),
        viewer: "white",
        homeSide: "left",
      }),
    );

    expect(button("Point 6: 11 White checkers")).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(button("Bar: empty")).toHaveFocus();
  });

  it("keeps each board's own tab stop when two boards share a page", async () => {
    const user = userEvent.setup();
    render(
      <>
        {boardElement({
          view: boardFixture("opening"),
          viewer: "white",
          label: "First",
        })}
        {boardElement({
          view: boardFixture("opening"),
          viewer: "black",
          label: "Second",
        })}
      </>,
    );

    await user.tab();
    expect(button(/^Point 1:/, "First")).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(button(/^Point 2:/, "First")).toHaveFocus();
    await user.tab();
    expect(button(/^Point 1:/, "Second")).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(button(/^Point 24:/, "Second")).toHaveFocus();
  });
});
