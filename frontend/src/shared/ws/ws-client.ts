import type { WireIssue } from "../api/wire";
import type { CommandId, TurnId } from "../api/wire-ids";
import { toClientMessage } from "../match/client-messages";
import type { ErrorCode, GameCommand, MatchMessage } from "../match/match-types";
import { parseServerFrame } from "../match/server-frame";
import type { ReadonlyStore } from "../store/readonly-store";
import { randomCommandId } from "./command-id";
import { type ConnectionState, MatchLink } from "./match-link";
import type { Scheduler } from "./scheduler";
import type { SocketFactory } from "./socket";
import { type ListenerOptions, TypedEmitter } from "./typed-emitter";

export type { ConnectionState, ConnectionStatus } from "./match-link";

/** How a command ended. */
export type CommandOutcome =
  /** The server applied it now, or had already (`duplicate`) under the same id. */
  | { readonly kind: "applied"; readonly duplicate: boolean }
  /** The server refused it. */
  | { readonly kind: "refused"; readonly code: ErrorCode; readonly message: string }
  /** The client stopped for good before an answer came. */
  | { readonly kind: "dropped" };

/** An `error` frame that answers no command this client is waiting on. */
export interface Refusal {
  readonly cmdId: CommandId | null;
  readonly code: ErrorCode;
  readonly message: string;
}

/** A frame that could not be read, and why. */
export interface InvalidFrame {
  readonly issues: readonly WireIssue[];
}

/** The events of a {@link WsClient} (TY503). */
export interface WsClientEvents {
  /** A connection opened and said `hello`; `reconnect` after an earlier one opened. */
  readonly opened: { readonly reconnect: boolean };
  /** A snapshot, an event, the presence or a decision. */
  readonly message: MatchMessage;
  /** An `error` frame that answers none of the pending commands. */
  readonly refusal: Refusal;
  /** A frame that the schema or the mappers refused; it is never a message. */
  readonly invalidFrame: InvalidFrame;
}

/** What a {@link WsClient} needs. */
export interface WsClientOptions {
  /** The match's socket, such as `ws://localhost:3000/ws/matches/m-1`. */
  readonly url: string;
  /** Opens sockets: the browser's, or a test's fake. */
  readonly socketFactory: SocketFactory;
  /** Waits between reconnections: the browser's timers, or a test's manual clock. */
  readonly scheduler: Scheduler;
  /** The `seq` of the last event the caller applied, sent in every `hello`. */
  readonly lastSeq: () => number;
  /** Starts a new guest session after a 4401; it may reject. */
  readonly renewSession: () => Promise<unknown>;
  /** The jitter's random source; `Math.random` when left out. */
  readonly random?: () => number;
  /** Makes command ids; UUIDv7 from the clock and Web Crypto when left out. */
  readonly createCommandId?: () => CommandId;
}

interface PendingCommand {
  readonly frame: string;
  readonly settle: (outcome: CommandOutcome) => void;
}

/**
 * The transport of one match for a player (ADR-005, BG-24): over a {@link MatchLink},
 * which opens `/ws/matches/{id}`, says `hello` with the last applied `seq` on every
 * connection and reconnects by close code with a jittered backoff, it reads every frame
 * with the generated schemas and the match's mappers. Each command gets a UUIDv7
 * `cmd_id` and stays pending until an `ack` or an `error` carries its id; after every
 * reconnect the pending commands are sent again, after `hello`, with the same ids, which
 * the server acknowledges as duplicates if it had applied them.
 *
 * The connection's status is a Zustand vanilla store ({@link store}); frames are typed
 * events ({@link on}). Sockets, timers, randomness and ids are injected, so tests run
 * without a network or a clock.
 */
export class WsClient {
  /** The connection's status, for `useStore`. */
  readonly store: ReadonlyStore<ConnectionState>;
  readonly #link: MatchLink;
  readonly #createCommandId: () => CommandId;
  readonly #events = new TypedEmitter<WsClientEvents>();
  readonly #pending = new Map<CommandId, PendingCommand>();

  constructor(options: WsClientOptions) {
    this.#createCommandId = options.createCommandId ?? randomCommandId;
    this.#link = new MatchLink({
      url: options.url,
      socketFactory: options.socketFactory,
      scheduler: options.scheduler,
      lastSeq: options.lastSeq,
      renewSession: options.renewSession,
      ...(options.random === undefined ? {} : { random: options.random }),
      onOpen: (reconnect) => {
        this.#onOpen(reconnect);
      },
      onFrame: (text) => this.#onFrame(text),
      onRefused: () => {
        this.#dropPending();
      },
    });
    this.store = this.#link.store;
  }

  /**
   * Listens to an event.
   *
   * @param type - `opened`, `message`, `refusal` or `invalidFrame`.
   * @param listener - Called with each payload.
   * @param options - An optional signal that removes the listener when it aborts.
   * @returns A function that removes the listener.
   */
  on<K extends keyof WsClientEvents>(
    type: K,
    listener: (payload: WsClientEvents[K]) => void,
    options?: ListenerOptions,
  ): () => void {
    return this.#events.on(type, listener, options);
  }

  /**
   * Connects, and stays connected until `signal` aborts or the server refuses for good
   * (4403, 4404, 4426, 4429, 1009). Aborting closes the socket with 1000 and cancels any
   * waiting reconnection; pending commands are kept for the next `connect`.
   *
   * @param signal - Ends the connection when it aborts; nothing happens if it already has.
   * @throws Error when the client is already connected.
   */
  connect(signal: AbortSignal): void {
    this.#link.connect(signal);
  }

  /**
   * Says `hello` again with the last applied `seq`, so the server sends what was
   * missed, the presence and the pending decision.
   *
   * @returns `true` when a socket was open to send it.
   */
  resync(): boolean {
    return this.#link.resync();
  }

  /**
   * Sends a game command now, or after the next `hello` when no socket is open.
   *
   * @param command - What the side does.
   * @param turnId - The `turn_id` of the decision it answers.
   * @returns The outcome, once the server answers or the client stops for good; it
   *   never rejects.
   */
  send(command: GameCommand, turnId: TurnId): Promise<CommandOutcome> {
    const cmdId = this.#createCommandId();
    const frame = JSON.stringify(toClientMessage(command, cmdId, turnId));
    return new Promise<CommandOutcome>((resolve) => {
      this.#pending.set(cmdId, { frame, settle: resolve });
      this.#link.send(frame);
    });
  }

  #onOpen(reconnect: boolean): void {
    for (const pending of this.#pending.values()) {
      this.#link.send(pending.frame);
    }
    this.#events.emit("opened", { reconnect });
  }

  #onFrame(text: string): boolean {
    const frame = parseServerFrame(text);
    if (!frame.ok) {
      this.#events.emit("invalidFrame", { issues: frame.issues });
      return false;
    }
    const { message } = frame;
    switch (message.type) {
      case "ack":
        this.#settle(message.cmdId, { kind: "applied", duplicate: message.duplicate });
        break;
      case "error":
        if (message.cmdId !== null && this.#pending.has(message.cmdId)) {
          this.#settle(message.cmdId, {
            kind: "refused",
            code: message.code,
            message: message.message,
          });
          break;
        }
        this.#events.emit("refusal", {
          cmdId: message.cmdId,
          code: message.code,
          message: message.message,
        });
        break;
      case "snapshot":
      case "event":
      case "presence":
      case "decision_required":
        this.#events.emit("message", message);
        break;
    }
    return true;
  }

  #settle(cmdId: CommandId, outcome: CommandOutcome): void {
    const pending = this.#pending.get(cmdId);
    if (pending === undefined) {
      return;
    }
    this.#pending.delete(cmdId);
    pending.settle(outcome);
  }

  #dropPending(): void {
    const pending = [...this.#pending.values()];
    this.#pending.clear();
    for (const command of pending) {
      command.settle({ kind: "dropped" });
    }
  }
}
