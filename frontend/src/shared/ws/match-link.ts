import { createStore, type StoreApi } from "zustand/vanilla";

import { helloMessage } from "../match/client-messages";
import type { ReadonlyStore } from "../store/readonly-store";
import { reconnectDelay } from "./backoff";
import { closePolicy, type RefusalReason } from "./close-codes";
import type { Scheduler } from "./scheduler";
import type { MatchSocket, SocketFactory } from "./socket";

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

/** The state of {@link MatchLink.store}. */
export interface ConnectionState {
  readonly status: ConnectionStatus;
}

/** What a {@link MatchLink} needs. */
export interface MatchLinkOptions {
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
  /**
   * A connection opened and said `hello`; `reconnect` after an earlier one opened. What
   * the owner resends goes through {@link MatchLink.send}.
   */
  readonly onOpen: (reconnect: boolean) => void;
  /**
   * A frame arrived. Returns whether the owner could read it: a frame it could read
   * proves the connection works, so the backoff starts again.
   */
  readonly onFrame: (text: string) => boolean;
  /** The server stopped the connection for good (4403, 4404, 4426, 4429, 1009). */
  readonly onRefused: () => void;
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
 * The life of one match socket (ADR-005, BG-24), whoever reads its frames: it opens
 * `/ws/matches/{id}`, says `hello` with the last applied `seq` on every connection, and
 * reconnects by close code with a jittered backoff. It knows no message: its owner reads
 * the frames (`WsClient` for a player, `WatchClient` for a watcher, BG-71), so the
 * reconnect rules exist once.
 *
 * The connection's status is a Zustand vanilla store ({@link store}). Sockets, timers
 * and randomness are injected, so tests run without a network or a clock.
 */
export class MatchLink {
  /** The connection's status, for `useStore`. */
  readonly store: ReadonlyStore<ConnectionState>;
  readonly #store: StoreApi<ConnectionState>;
  readonly #options: MatchLinkOptions;
  readonly #random: () => number;
  #run: Run | undefined;
  #socketCount = 0;
  #everOpened = false;

  constructor(options: MatchLinkOptions) {
    this.#options = options;
    this.#random = options.random ?? Math.random;
    this.#store = createStore<ConnectionState>()(() => ({ status: IDLE }));
    this.store = this.#store;
  }

  /**
   * Connects, and stays connected until `signal` aborts or the server refuses for good.
   * Aborting closes the socket with 1000 and cancels any waiting reconnection.
   *
   * @param signal - Ends the connection when it aborts; nothing happens if it already has.
   * @throws Error when the link is already connected.
   */
  connect(signal: AbortSignal): void {
    if (this.#run !== undefined) {
      throw new Error("This client is already connected: abort its signal first.");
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
   * Says `hello` again with the last applied `seq`, so the server sends what was missed.
   *
   * @returns `true` when a socket was open to send it.
   */
  resync(): boolean {
    return this.send(JSON.stringify(helloMessage(this.#options.lastSeq())));
  }

  /**
   * Sends a text frame on the open socket.
   *
   * @param frame - The frame's text.
   * @returns `true` when a socket was open to send it; the owner resends on the next
   *   `onOpen` otherwise.
   */
  send(frame: string): boolean {
    const run = this.#run;
    if (run?.open !== true || run.socket === undefined) {
      return false;
    }
    run.socket.send(frame);
    return true;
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
    run.open = true;
    this.#setStatus({ kind: "open" });
    run.socket?.send(JSON.stringify(helloMessage(this.#options.lastSeq())));
    const reconnect = this.#everOpened;
    this.#everOpened = true;
    this.#options.onOpen(reconnect);
  }

  #onMessage(run: Run, text: string): void {
    // The server answered: this connection works, so the backoff starts again.
    if (this.#options.onFrame(text)) {
      run.attempt = 0;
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
      this.#options.onRefused();
    }
    this.#setStatus(status);
  }

  #setStatus(status: ConnectionStatus): void {
    this.#store.setState({ status });
  }
}
