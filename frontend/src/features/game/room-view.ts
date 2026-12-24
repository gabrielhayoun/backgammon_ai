import type { BoardPosition, Side } from "../../domain/board";
import { type MoveInputState, positionAfter } from "../../domain/move";
import type { UserId } from "../../shared/api";
import { type GameState, type Seats, viewerOf } from "../../shared/match";

/**
 * The position the board shows: the server's, with the moves of the pending play drawn
 * on it until they are confirmed.
 *
 * @param game - The game as the server sent it.
 * @param mover - The side of the pending play, if any.
 * @param input - Its move input, if any.
 * @returns The position to draw.
 */
export function shownPosition<P>(
  game: GameState,
  mover: Side | null,
  input: MoveInputState<P> | null,
): BoardPosition {
  return mover === null || input === null
    ? game.position
    : positionAfter(game.position, mover, input.walk.moves);
}

/**
 * Tells whether one person holds both seats: a hot-seat match on one device.
 *
 * @param seats - The match's seats.
 * @returns `true` when the same user sits on both sides.
 */
export function isHotSeat(seats: Seats): boolean {
  return seats.white.id === seats.black.id;
}

/**
 * Chooses the side drawn at the bottom (BG-27, spec Q004): the player's seat; in
 * hot-seat, the side that must decide, or else the side on turn, so each player sees
 * their own home board and numbering.
 *
 * @param seats - The match's seats, once known.
 * @param me - The user this page plays as.
 * @param deciding - The side of the pending decision, if any.
 * @param onTurn - The side on turn in the current game, if any.
 * @returns The viewer's side; White when nothing says otherwise.
 */
export function viewerFor(
  seats: Seats | null,
  me: UserId,
  deciding: Side | null,
  onTurn: Side | null,
): Side {
  if (seats === null) {
    return "white";
  }
  if (!isHotSeat(seats)) {
    return viewerOf(seats, me);
  }
  return deciding ?? onTurn ?? "white";
}
