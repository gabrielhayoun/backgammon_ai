/**
 * The notation of moves for display: `13/7`, `bar/22`, `6/off`, `*` after a hit, in the
 * mover's pip numbers. It lives in the domain since BG-27, where typed notation is
 * resolved against the legal-move graph; the session's moves use it from here.
 *
 * @packageDocumentation
 */

export { formatMove, formatMoves } from "../../domain/move";
