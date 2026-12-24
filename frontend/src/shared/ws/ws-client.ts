import { createStore, type StoreApi } from "zustand/vanilla";

import type { WireIssue } from "../api/wire";
import type { CommandId, TurnId } from "../api/wire-ids";
import { helloMessage, toClientMessage } from "../match/client-messages";
import type { ErrorCode, GameCommand, MatchMessage } from "../match/match-types";
import { parseServerFrame } from "../match/server-frame";
import type { ReadonlyStore } from "../store/readonly-store";
import { reconnectDelay } from "./backoff";
import { closePolicy, type RefusalReason } from "./close-codes";
import { randomCommandId } from "./command-id";
import type { Scheduler } from "./scheduler";
import type { MatchSocket, SocketFactory } from "./socket";
import { type ListenerOptions, TypedEmitter } from "./typed-emitter";

/** Where the connection stands. */
export type ConnectionStatus =
  /** Never connected. */
  | { readonly kind: "idle" }
  /** A socket is opening; attempt 0 is the first since `connect` or the last frame. */
  | { readonly kind: "connecting"; readonly attempt: number }
  /** Open, and `hello` sent. */
  | { readonly kind: "open" }
  /** Waiting before reconnection attempt `attempt`. */
  | { readonly kind: "waiting"; readonly attempt: number; readonly delayMs: number }
  /** The server did not know the session (4401): a new guest session is on its way. */
  | { readonly kind: "renewing-session" }
  /** Stopped by the application, whose signal aborted. */
  | { readonly kind: "closed" }
  /** Stopped for good by the server. */
  | { readonly kind: "refused"; readonly reason: RefusalReason };

/** The state of {@link WsClient.store}. */
export interface ConnectionState {
  readonly status: ConnectionStatus;
}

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

/** One `connect`: its socket, its count of failed attempts, and how to stop it. */
interface Run {
  readonly detach: () => void;
  attempt: number;
  socketId: number;
  socket: MatchSocket | undefined;
  open: boolean;
  cancelTimer: (() => void) | undefined;
  stopped: boolean;
}

const IDLE: ConnectionStatus = Object.freeze({ kind: "idle" });
const NORMAL_CLOSURE = 1000;
const CLOSE_REASON = "left the match";

/**
 * The transport of one match (ADR-005, BG-24): it opens `/ws/matches/{id}`, says `hello`
 * with the last applied `seq` on every connection, reads every frame with the generated
 * schemas and the match's mappers, and reconnects by close code with a jittered
 * backoff. Each command gets a UUIDv7 `cmd_id` and stays pending until an `ack` or an
 * `error` carries its id; after every reconnect the pending commands are sent again,
 * after `hello`, with the same ids, which the server acknowledges as duplicates if it
 * had applied them.
 *
 * The connection's status is a Zustand vanilla store ({@link store}); frames are typed
 * events ({@link on}). Sockets, timers, randomness and ids are injected, so tests run
 * without a network or a clock.
 */
export class WsClient {
  /** The connection's status, for `useStore`. */
  readonly store: ReadonlyStore<ConnectionState>;
  readonly #store: StoreApi<ConnectionState>;
  readonly #options: WsClientOptions;
  readonly #random: () => number;
  readonly #createCommandId: () => CommandId;
  readonly #events = new TypedEmitter<WsClientEvents>();
  readonly #pending = new Map<CommandId, PendingCommand>();
  #run: Run | undefined;
  #socketCount = 0;
  #everOpened = false;

  constructor(options: WsClientOptions) {
    this.#options = options;
    this.#random = options.random ?? Math.random;
    this.#createCommandId = options.createCommandId ?? randomCommandId;
    this.#store = createStore<ConnectionState>()(() => ({ status: IDLE }));
    this.store = this.#store;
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
   * (4403, 4404, 4426, 1009). Aborting closes the socket with 1000 and cancels any
   * waiting reconnection; pending commands are kept for the next `connect`.
   *
   * @param signal - Ends the connection when it aborts; nothing happens if it already has.
   * @throws Error when the client is already connected.
   */
  connect(signal: AbortSignal): void {
    if (this.#run !== undefined) {
      throw new Error("This WsClient is already connected: abort its signal first.");
    }
    if (signal.aborted) {
      return;
    }
    const onAbort = (): void => {
      this.#stop(run, { kind: "closed" });
    };
    const run: Run = {
      detach: () => {
        signal.removeEventListener("abort", onAbort);
      },
      attempt: 0,
      socketId: 0,
      socket: undefined,
      open: false,
      cancelTimer: undefined,
      stopped: false,
    };
    this.#run = run;
    signal.addEventListener("abort", onAbort, { once: true });
    this.#open(run);
  }

  /**
   * Says `hello` again with the last applied `seq`, so the server sends what was
   * missed, the presence and the pending decision.
   *
   * @returns `true` when a socket was open to send it.
   */
  resync(): boolean {
    const run = this.#run;
    if (run?.open !== true || run.socket === undefined) {
      return false;
    }
    run.socket.send(JSON.stringify(helloMessage(this.#options.lastSeq())));
    return true;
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
      const run = this.#run;
      if (run?.open === true) {
        run.socket?.send(frame);
      }
    });
  }

  #open(run: Run): void {
    run.cancelTimer = undefined;
    this.#socketCount += 1;
    const socketId = this.#socketCount;
    const current = (): boolean => !run.stopped && run.socketId === socketId;
    this.#setStatus({ kind: "connecting", attempt: run.attempt });
    run.socketId = socketId;
    run.socket = this.#options.socketFactory(this.#options.url, {
      onOpen: () => {
        if (current()) {
          this.#onOpen(run);
        }
      },
      onMessage: (text) => {
        if (current()) {
          this.#onMessage(run, text);
        }
      },
      onClose: (code) => {
        if (current()) {
          this.#onClose(run, code);
        }
      },
    });
  }

  #onOpen(run: Run): void {
    const { socket } = run;
    run.open = true;
    this.#setStatus({ kind: "open" });
    socket?.send(JSON.stringify(helloMessage(this.#options.lastSeq())));
    for (const pending of this.#pending.values()) {
      socket?.send(pending.frame);
    }
    const reconnect = this.#everOpened;
    this.#everOpened = true;
    this.#events.emit("opened", { reconnect });
  }

  #onMessage(run: Run, text: string): void {
    const frame = parseServerFrame(text);
    if (!frame.ok) {
      this.#events.emit("invalidFrame", { issues: frame.issues });
      return;
    }
    // The server answered: this connection works, so the backoff starts again.
    run.attempt = 0;
    const { message } = frame;
    switch (message.type) {
      case "ack":
        this.#settle(message.cmdId, { kind: "applied", duplicate: message.duplicate });
        return;
      case "error":
        if (message.cmdId !== null && this.#pending.has(message.cmdId)) {
          this.#settle(message.cmdId, {
            kind: "refused",
            code: message.code,
            message: message.message,
          });
          return;
        }
        this.#events.emit("refusal", {
          cmdId: message.cmdId,
          code: message.code,
          message: message.message,
        });
        return;
      case "snapshot":
      case "event":
      case "presence":
      case "decision_required":
        this.#events.emit("message", message);
        return;
    }
  }

  #onClose(run: Run, code: number): void {
    run.open = false;
    run.socket = undefined;
    const policy = closePolicy(code);
    switch (policy.kind) {
      case "retry":
        this.#retryLater(run);
        return;
      case "retry-now":
        this.#open(run);
        return;
      case "renew-session":
        void this.#renewThenRetry(run);
        return;
      case "stop":
        this.#stop(run, { kind: "refused", reason: policy.reason });
        return;
    }
  }

  #retryLater(run: Run): void {
    const delayMs = reconnectDelay(run.attempt, this.#random);
    run.attempt += 1;
    this.#setStatus({ kind: "waiting", attempt: run.attempt, delayMs });
    // Stopping cancels the timer, so the task only runs for a live run.
    run.cancelTimer = this.#options.scheduler.schedule(delayMs, () => {
      this.#open(run);
    });
  }

  async #renewThenRetry(run: Run): Promise<void> {
    this.#setStatus({ kind: "renewing-session" });
    try {
      await this.#options.renewSession();
    } catch {
      // A failed renewal is a failed attempt: the backoff below covers it.
    }
    if (!run.stopped) {
      this.#retryLater(run);
    }
  }

  #settle(cmdId: CommandId, outcome: CommandOutcome): void {
    const pending = this.#pending.get(cmdId);
    if (pending === undefined) {
      return;
    }
    this.#pending.delete(cmdId);
    pending.settle(outcome);
  }

  // Called once per run: the abort listener is removed here, and closes only reach a
  // run that has not stopped.
  #stop(run: Run, status: ConnectionStatus): void {
    run.stopped = true;
    run.detach();
    run.cancelTimer?.();
    const { socket } = run;
    run.socket = undefined;
    run.open = false;
    this.#run = undefined;
    if (status.kind === "closed") {
      socket?.close(NORMAL_CLOSURE, CLOSE_REASON);
    } else {
      const pending = [...this.#pending.values()];
      this.#pending.clear();
      for (const command of pending) {
        command.settle({ kind: "dropped" });
      }
    }
    this.#setStatus(status);
  }

  #setStatus(status: ConnectionStatus): void {
    this.#store.setState({ status });
  }
}
