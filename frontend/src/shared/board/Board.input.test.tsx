import { fireEvent, screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import {
  BoardGeometry,
  type BoardTarget,
  centerOf,
  CENTERED_CUBE,
  NO_DICE,
  targetRect,
  toPointNumber,
} from "../../domain/board";
import { positionOf } from "../../test/builders/board";
import { renderBoard } from "../../test/render-board";
import type { BoardInput } from "./Board";

const POINT_13: BoardTarget = { kind: "point", point: toPointNumber(13) };
const POINT_7: BoardTarget = { kind: "point", point: toPointNumber(7) };
const VIEW = {
  position: positionOf({ white: { 13: 5, 8: 3 }, black: { 6: 2 } }),
  dice: NO_DICE,
  cube: CENTERED_CUBE,
};
const GEOMETRY = new BoardGeometry(1, { viewer: "white", homeSide: "right" });
const SCALE = 40;

function input(overrides: Partial<BoardInput> = {}): BoardInput {
  return {
    side: "white",
    movable: [POINT_13],
    selected: null,
    onPress: vi.fn<(target: BoardTarget) => void>(),
    onDragStart: vi.fn<(target: BoardTarget) => void>(),
    onDragEnd: vi.fn<(target: BoardTarget | null) => void>(),
    ...overrides,
  };
}

function renderInput(boardInput: BoardInput, highlights: readonly BoardTarget[] = []) {
  renderBoard({ view: VIEW, viewer: "white", highlights, input: boardInput });
  const board = screen.getByRole("group", { name: "Backgammon board" });
  // jsdom lays nothing out: the board gets a size, as a browser would give it.
  vi.spyOn(board, "getBoundingClientRect").mockReturnValue(
    DOMRect.fromRect({
      x: 0,
      y: 0,
      width: GEOMETRY.width * SCALE,
      height: GEOMETRY.height * SCALE,
    }),
  );
  return within(board);
}

/** The page position of a target's centre on the sized board. */
function pageCenter(target: BoardTarget) {
  const center = centerOf(targetRect(GEOMETRY, target));
  return { clientX: center.x * SCALE, clientY: center.y * SCALE };
}

function drag(from: HTMLElement, to: BoardTarget, pointerType = "mouse") {
  const start = pageCenter(POINT_13);
  const end = pageCenter(to);
  fireEvent.pointerDown(from, { pointerId: 1, button: 0, pointerType, ...start });
  fireEvent.pointerMove(from, { pointerId: 1, pointerType, ...end });
  fireEvent.pointerUp(from, { pointerId: 1, pointerType, ...end });
  fireEvent.click(from);
}

describe("Board with input", () => {
  it("names the movable, selected and highlighted targets", () => {
    const board = renderInput(
      input({ movable: [POINT_13, POINT_7], selected: POINT_13 }),
      [POINT_7],
    );

    expect(
      board.getByRole("button", { name: "Point 13: 5 White checkers, selected" }),
    ).toBeVisible();
    expect(
      board.getByRole("button", { name: "Point 7: empty, can move, highlighted" }),
    ).toBeVisible();
    expect(
      board.getByRole("button", { name: "Point 8: 3 White checkers" }),
    ).toBeVisible();
  });

  it("outlines the selection with a dashed stroke", () => {
    renderInput(input({ selected: POINT_13 }));

    const outline = screen
      .getByTestId("board-drawing")
      .querySelector("[data-selected]");
    expect(outline?.getAttribute("data-selected")).toBe("point-13");
    expect(outline?.getAttribute("stroke-dasharray")).not.toBeNull();
  });

  it("says how to move checkers in the board's description", () => {
    renderInput(input());

    expect(
      screen.getByRole("group", { name: "Backgammon board" }),
    ).toHaveAccessibleDescription(
      /Enter or Space picks up a checker or puts it down; Escape puts it back\./,
    );
  });

  it("reports a press by click, and by Enter on the focused target", async () => {
    const boardInput = input();
    const board = renderInput(boardInput);
    const point8 = board.getByRole("button", { name: "Point 8: 3 White checkers" });

    await userEvent.click(point8);
    point8.focus();
    await userEvent.keyboard("{Enter}");

    expect(boardInput.onPress).toHaveBeenCalledTimes(2);
    expect(boardInput.onPress).toHaveBeenLastCalledWith({ kind: "point", point: 8 });
  });

  it("drags a movable checker to the target under the pointer, without a press", () => {
    const boardInput = input();
    const board = renderInput(boardInput);

    drag(board.getByRole("button", { name: /^Point 13/ }), POINT_7, "touch");

    expect(boardInput.onDragStart).toHaveBeenCalledWith(POINT_13);
    expect(boardInput.onDragEnd).toHaveBeenCalledWith(POINT_7);
    expect(boardInput.onPress).not.toHaveBeenCalled();
  });

  it("draws the lifted checker under the pointer while it is dragged", () => {
    const board = renderInput(input());
    const source = board.getByRole("button", { name: /^Point 13/ });
    const drawing = screen.getByTestId("board-drawing");
    const top = () => drawing.querySelector('[data-checker="white-13-4"] circle');
    const before = top()?.getAttribute("cx");

    fireEvent.pointerDown(source, { pointerId: 3, button: 0, ...pageCenter(POINT_13) });
    fireEvent.pointerMove(source, { pointerId: 3, ...pageCenter(POINT_7) });

    expect(top()?.getAttribute("cx")).not.toBe(before);
    expect(Number(top()?.getAttribute("cx"))).toBeCloseTo(
      centerOf(targetRect(GEOMETRY, POINT_7)).x,
    );
  });

  it("lets go when the drag is cancelled", () => {
    const boardInput = input();
    const board = renderInput(boardInput);
    const source = board.getByRole("button", { name: /^Point 13/ });

    fireEvent.pointerDown(source, { pointerId: 2, button: 0, ...pageCenter(POINT_13) });
    fireEvent.pointerMove(source, { pointerId: 2, ...pageCenter(POINT_7) });
    fireEvent.pointerCancel(source, { pointerId: 2 });

    expect(boardInput.onDragEnd).toHaveBeenCalledWith(null);
  });

  it("presses instead of dragging when the pointer barely moves", () => {
    const boardInput = input();
    const board = renderInput(boardInput);
    const source = board.getByRole("button", { name: /^Point 13/ });
    const start = pageCenter(POINT_13);

    fireEvent.pointerDown(source, { pointerId: 1, button: 0, ...start });
    fireEvent.pointerMove(source, {
      pointerId: 1,
      clientX: start.clientX + 2,
      clientY: start.clientY,
    });
    fireEvent.pointerUp(source, { pointerId: 1, ...start });
    fireEvent.click(source);

    expect(boardInput.onDragStart).not.toHaveBeenCalled();
    expect(boardInput.onPress).toHaveBeenCalledWith(POINT_13);
  });

  it.each([
    { case: "a checker that cannot move", name: /^Point 8/, button: 0 },
    { case: "the right mouse button", name: /^Point 13/, button: 2 },
  ])("does not drag $case", ({ name, button }) => {
    const boardInput = input();
    const board = renderInput(boardInput);
    const target = board.getByRole("button", { name });

    fireEvent.pointerDown(target, {
      pointerId: 1,
      button,
      pointerType: "mouse",
      ...pageCenter(POINT_13),
    });
    fireEvent.pointerMove(target, {
      pointerId: 1,
      pointerType: "mouse",
      ...pageCenter(POINT_7),
    });
    fireEvent.pointerUp(target, {
      pointerId: 1,
      pointerType: "mouse",
      ...pageCenter(POINT_7),
    });

    expect(boardInput.onDragStart).not.toHaveBeenCalled();
    expect(boardInput.onDragEnd).not.toHaveBeenCalled();
  });

  it("drops off the board as a let-go", () => {
    const boardInput = input();
    const board = renderInput(boardInput);
    const source = board.getByRole("button", { name: /^Point 13/ });

    fireEvent.pointerDown(source, { pointerId: 1, button: 0, ...pageCenter(POINT_13) });
    fireEvent.pointerMove(source, { pointerId: 1, clientX: -50, clientY: -50 });
    fireEvent.pointerUp(source, { pointerId: 1, clientX: -50, clientY: -50 });

    expect(boardInput.onDragEnd).toHaveBeenCalledWith(null);
  });
});

describe("Board without input", () => {
  it("stays read-only: no press, no drag, the names of BG-15", async () => {
    renderBoard({ view: VIEW, viewer: "white" });
    const target = screen.getByRole("button", { name: "Point 13: 5 White checkers" });

    await userEvent.click(target);
    fireEvent.pointerDown(target, { pointerId: 1, button: 0 });

    expect(
      screen.getByTestId("board-drawing").querySelector("[data-selected]"),
    ).toBeNull();
  });
});
