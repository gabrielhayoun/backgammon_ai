import { type RefObject, useEffectEvent, useLayoutEffect } from "react";

import {
  type BoardGeometry,
  type BoardView,
  centerOf,
  type Vec2,
} from "../../domain/board";
import { type CheckerFlight, checkerFlights } from "../../domain/move";
import { diceRects } from "./board-drawing";
import type { BoardMotion } from "./board-motion";

/** How high a hopping checker rises at mid-flight, in checker diameters. */
const HOP_LIFT = 0.6;
/** Of a hit's duration, how long the hit checker waits before it flies to the bar. */
const HIT_DELAY = 0.4;

function translate(by: Vec2): string {
  return `translate(${String(by.x)}px, ${String(by.y)}px)`;
}

function fly(element: Element, flight: CheckerFlight, durationMs: number): Animation {
  // The checker is drawn at its new place: it starts where it was and comes home.
  const offset = { x: flight.from.x - flight.to.x, y: flight.from.y - flight.to.y };
  const home = translate({ x: 0, y: 0 });
  if (flight.kind === "hit") {
    return element.animate([{ transform: translate(offset) }, { transform: home }], {
      delay: durationMs * HIT_DELAY,
      duration: durationMs * (1 - HIT_DELAY),
      easing: "ease-out",
      fill: "backwards",
    });
  }
  const top = { x: offset.x / 2, y: offset.y / 2 - HOP_LIFT };
  return element.animate(
    [
      { transform: translate(offset) },
      { transform: translate(top), offset: 0.5 },
      { transform: home },
    ],
    { duration: durationMs, easing: "ease-in-out" },
  );
}

function tumble(
  element: Element,
  center: Vec2,
  turns: number,
  durationMs: number,
): Animation {
  // Turns and grows the die around its centre: SVG transforms turn around the origin.
  const around = (rotate: number, scale: number) =>
    `translate(${String(center.x)}px, ${String(center.y)}px) rotate(${String(rotate)}deg) scale(${String(scale)}) translate(${String(-center.x)}px, ${String(-center.y)}px)`;
  return element.animate(
    [
      { transform: around(-180 * turns, 0.4), opacity: 0 },
      { transform: around(20 * turns, 1.15), opacity: 1, offset: 0.65 },
      { transform: around(0, 1), opacity: 1 },
    ],
    { duration: durationMs, easing: "ease-out" },
  );
}

function animate(
  board: Element,
  geometry: BoardGeometry,
  view: BoardView,
  motion: BoardMotion,
): readonly Animation[] {
  if (motion.kind === "move") {
    return checkerFlights(geometry, motion.before, motion.side, motion.move).flatMap(
      (flight) => {
        const element = board.querySelector(`[data-checker="${flight.id}"]`);
        return element === null ? [] : [fly(element, flight, motion.durationMs)];
      },
    );
  }
  if (view.dice.kind !== "rolled") {
    return [];
  }
  const rects = diceRects(geometry.diceAnchor(view.dice.roller), geometry.unit);
  return [...board.querySelectorAll("[data-dice] [data-die]")].flatMap((die, index) => {
    const rect = rects[index];
    return rect === undefined
      ? []
      : [tumble(die, centerOf(rect), index === 0 ? 1 : -1, motion.durationMs)];
  });
}

/**
 * Plays a board motion once, with the Web Animations API (BG-28, spec Q001): the board
 * has drawn the new state, and each animated element starts where it was before
 * (a layout effect, so the new state never flashes). A hop rises on the way; a hit
 * checker flies to the bar once the hop is under way; dice turn and grow into place.
 * Every other checker keeps its element, thanks to the stable ids (ADR-007).
 *
 * @param board - The board's element, which holds the drawing.
 * @param geometry - The board's layout.
 * @param view - What the board shows now.
 * @param motion - The motion to play, or `null`.
 */
export function useBoardMotion(
  board: RefObject<HTMLDivElement | null>,
  geometry: BoardGeometry,
  view: BoardView,
  motion: BoardMotion | null,
): void {
  const play = useEffectEvent((): readonly Animation[] => {
    const element = board.current;
    return element === null || motion === null
      ? []
      : animate(element, geometry, view, motion);
  });
  const id = motion?.id ?? null;
  useLayoutEffect(() => {
    if (id === null) {
      return undefined;
    }
    const animations = play();
    return () => {
      for (const animation of animations) {
        animation.cancel();
      }
    };
  }, [id]);
}
