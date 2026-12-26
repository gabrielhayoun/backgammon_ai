/**
 * What the client does after the match's socket closes, by close code (BG-24, the
 * handshake page of the protocol chapter). The application's refusals are 4000 plus the
 * HTTP status REST gives the same refusal; transport conditions use the registered
 * codes. A browser sees a refused handshake (a disallowed `Origin`) as 1006, like a
 * dropped network.
 *
 * @packageDocumentation
 */

/** Why the client stopped for good. */
export type RefusalReason =
  /** 4403: the user holds no seat in the match. */
  | "forbidden"
  /** 4404: no such match, or an id that cannot be one. */
  | "not-found"
  /**
   * 4429: the match has all the watchers it allows, or this address has (BG-67): trying
   * again at once would meet the same limit, so the page says so and stops.
   */
  | "limit-reached"
  /** 4426: the server does not speak this client's protocol version. */
  | "outdated"
  /** 1009: the client sent a frame longer than the server reads; resending it would fail again. */
  | "frame-too-large";

/** The client's answer to a close. */
export type ClosePolicy =
  /** Reconnect after a backoff (A015). */
  | { readonly kind: "retry" }
  /** Reconnect at once, then catch up with `hello`. */
  | { readonly kind: "retry-now" }
  /** Start a guest session again, then reconnect. */
  | { readonly kind: "renew-session" }
  /** Stop, and say why. */
  | { readonly kind: "stop"; readonly reason: RefusalReason };

const RETRY: ClosePolicy = Object.freeze({ kind: "retry" });

const POLICIES: ReadonlyMap<number, ClosePolicy> = new Map<number, ClosePolicy>([
  [1009, { kind: "stop", reason: "frame-too-large" }],
  [1013, { kind: "retry-now" }],
  [4401, { kind: "renew-session" }],
  [4403, { kind: "stop", reason: "forbidden" }],
  [4404, { kind: "stop", reason: "not-found" }],
  [4426, { kind: "stop", reason: "outdated" }],
  [4429, { kind: "stop", reason: "limit-reached" }],
]);

/**
 * Decides what to do after a close.
 *
 * @param code - The close code the socket reported.
 * @returns 1013: reconnect at once; 4401: renew the session, then reconnect; 4403,
 *   4404, 4426 and 1009: stop; any other code (1000, 1001, 1006, 1011, 1012, unknown
 *   codes): reconnect after a backoff.
 */
export function closePolicy(code: number): ClosePolicy {
  return POLICIES.get(code) ?? RETRY;
}
