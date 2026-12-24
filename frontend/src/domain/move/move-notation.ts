import type { GraphMove, MoveGraph, MoveGraphEdge, Route } from "./move-graph";

const BAR = 25;
const OFF = 0;
const MOST_REPEATS = 4;

/** What notation needs of a move: where it starts and ends, and whether it hits. */
export type NotatedMove = Pick<GraphMove, "from" | "to" | "hit">;

function placeName(pipNumber: number): string {
  if (pipNumber === BAR) {
    return "bar";
  }
  return pipNumber === OFF ? "off" : String(pipNumber);
}

/**
 * Writes one checker move in backgammon notation, in the mover's pip numbers: `13/7`,
 * `bar/22`, `6/off`, with `*` after a hit. Display only: nothing here decides what is
 * legal (ADR-003).
 *
 * @param move - The move.
 * @returns Its notation.
 */
export function formatMove(move: NotatedMove): string {
  return `${placeName(move.from)}/${placeName(move.to)}${move.hit ? "*" : ""}`;
}

/**
 * Writes a play's moves in order, separated by spaces, such as `13/7 8/7`.
 *
 * @param moves - The play's moves.
 * @returns Their notation, or `no move` for an empty play.
 */
export function formatMoves(moves: readonly NotatedMove[]): string {
  return moves.length === 0 ? "no move" : moves.map(formatMove).join(" ");
}

/**
 * Writes the chained moves of one checker as one path, such as `13/9*` then `9/7` as
 * `13/9*\/7`.
 *
 * @param moves - Moves of one checker, each starting where the previous one ended.
 * @returns The path's notation; empty without moves.
 */
export function formatRoute(moves: readonly NotatedMove[]): string {
  const [first] = moves;
  if (first === undefined) {
    return "";
  }
  return moves.reduce(
    (text, move) => `${text}/${placeName(move.to)}${move.hit ? "*" : ""}`,
    placeName(first.from),
  );
}

/** Why typed notation was refused, with the faulty part as typed or written. */
export type NotationError =
  /** Not notation: `text` is the token that could not be read (empty for no text). */
  | { readonly kind: "syntax"; readonly text: string }
  /** No checker can make that move now. */
  | { readonly kind: "illegal"; readonly text: string }
  /** The move can be made in ways that end differently, listed in `routes`. */
  | {
      readonly kind: "ambiguous";
      readonly text: string;
      readonly routes: readonly Route[];
    };

/** Typed notation resolved to a path of the graph, or why it was refused. */
export type NotationResult =
  | { readonly ok: true; readonly edges: readonly MoveGraphEdge[] }
  | { readonly ok: false; readonly error: NotationError };

interface Hop {
  readonly from: number;
  readonly to: number;
}

const TOKEN = /^(?<path>[^()]+)(?:\((?<count>\d)\))?$/;
const PLACE = /^(?<place>bar|off|[1-9]|1\d|2[0-4])\*?$/;

function readPlace(text: string): number | null {
  const place = PLACE.exec(text)?.groups?.place;
  if (place === undefined) {
    return null;
  }
  if (place === "bar") {
    return BAR;
  }
  return place === "off" ? OFF : Number(place);
}

function readToken(token: string): readonly Hop[] | null {
  const match = TOKEN.exec(token);
  const count = Number(match?.groups?.count ?? "1");
  const places = (match?.groups?.path ?? "").split("/").map(readPlace);
  if (count < 1 || count > MOST_REPEATS || places.length < 2) {
    return null;
  }
  const hops: Hop[] = [];
  for (let index = 1; index < places.length; index += 1) {
    const from = places[index - 1];
    const to = places[index];
    if (from === null || from === undefined || to === null || to === undefined) {
      return null;
    }
    hops.push({ from, to });
  }
  return Array.from({ length: count }, () => hops).flat();
}

function hopText(hop: Hop): string {
  return `${placeName(hop.from)}/${placeName(hop.to)}`;
}

/**
 * Resolves typed notation to a path of the graph, from where the walk stands (ADR-003):
 * `13/7 8/7`, `13/7/6` (one checker), `13/6` (one checker, when only one way to get
 * there matters), `bar/22`, `6/off`, `13/7(2)` (twice); `*` is optional, case and
 * commas do not matter. Points are in the mover's numbering. Each hop must be a
 * destination of the walk at that point.
 *
 * @param walk - Where the turn stands.
 * @param text - What the player typed.
 * @returns The edges to follow, or the first problem found.
 */
export function resolveNotation<P>(walk: MoveGraph<P>, text: string): NotationResult {
  const tokens = text
    .toLowerCase()
    .split(/[\s,]+/)
    .filter(Boolean);
  if (tokens.length === 0) {
    return { ok: false, error: { kind: "syntax", text: "" } };
  }
  const hops: Hop[] = [];
  for (const token of tokens) {
    const read = readToken(token);
    if (read === null) {
      return { ok: false, error: { kind: "syntax", text: token } };
    }
    hops.push(...read);
  }
  let current = walk;
  const edges: MoveGraphEdge[] = [];
  for (const hop of hops) {
    const destination = current
      .destinations(hop.from)
      .find((candidate) => candidate.to === hop.to);
    const [route, ...others] = destination?.routes ?? [];
    if (destination === undefined || route === undefined) {
      return { ok: false, error: { kind: "illegal", text: hopText(hop) } };
    }
    if (others.length > 0) {
      return {
        ok: false,
        error: { kind: "ambiguous", text: hopText(hop), routes: destination.routes },
      };
    }
    current = current.follow(route.edges);
    edges.push(...route.edges);
  }
  return { ok: true, edges };
}
