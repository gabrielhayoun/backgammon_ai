import { type BoardPosition, countPips, type Side, SIDES } from "../../domain/board";
import { CheckerSwatch } from "../board";
import type { Presence, PresenceStatus, Seats, User } from "../match";
import { SIDE_NAMES } from "./match-text";
import { BADGE } from "./styles";

/** Props of {@link PlayerCards}. */
export interface PlayerCardsProps {
  readonly seats: Seats;
  /** The user this page plays as; `null` for a watcher, who plays no side. */
  readonly me: User | null;
  readonly presence: Presence | null;
  /** The position shown, for the pip counts; `null` between games. */
  readonly position: BoardPosition | null;
  /** The side that must decide now, if any. */
  readonly toAct: Side | null;
}

/**
 * One card per player (BG-27): the name (and "you"), the side with its checker colour,
 * the pip count of the position shown (it follows the moves made before confirming), the
 * presence, and a "To play" badge on the side that must decide.
 */
export function PlayerCards({
  seats,
  me,
  presence,
  position,
  toAct,
}: PlayerCardsProps) {
  return (
    <ul aria-label="Players" className="grid gap-2 sm:grid-cols-2">
      {SIDES.map((side) => (
        <PlayerCard
          key={side}
          side={side}
          user={seats[side]}
          you={me?.id === seats[side].id}
          presence={presence?.[side] ?? null}
          pips={position === null ? null : countPips(position, side)}
          toAct={toAct === side}
        />
      ))}
    </ul>
  );
}

interface PlayerCardProps {
  readonly side: Side;
  readonly user: User;
  readonly you: boolean;
  readonly presence: PresenceStatus | null;
  readonly pips: number | null;
  readonly toAct: boolean;
}

function PlayerCard({ side, user, you, presence, pips, toAct }: PlayerCardProps) {
  const details = [
    SIDE_NAMES[side],
    pips === null ? null : `${String(pips)} pips`,
    presence,
  ].filter((detail) => detail !== null);
  return (
    <li
      aria-label={`${SIDE_NAMES[side]}: ${user.displayName}`}
      className={`flex items-center gap-3 rounded-xl border px-3 py-2 ${toAct ? "border-ui-accent" : "border-ui-border"}`}
    >
      <CheckerSwatch side={side} />
      <div className="grid">
        <p className="font-semibold">{`${user.displayName}${you ? " (you)" : ""}`}</p>
        <p className="text-sm text-ui-text-muted">{details.join(", ")}</p>
      </div>
      {toAct ? <span className={`ml-auto ${BADGE}`}>To play</span> : null}
    </li>
  );
}
