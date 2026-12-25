import type { ReadonlyStore } from "../store/readonly-store";
import type { WatcherMessage } from "../match/match-types";
import { parseWatcherFrame } from "../match/server-frame";
import { type ConnectionState, MatchLink } from "./match-link";
import type { Scheduler } from "./scheduler";
import type { SocketFactory } from "./socket";
import { type ListenerOptions, TypedEmitter } from "./typed-emitter";
import type { InvalidFrame, Refusal } from "./ws-client";

/** What a watcher is told about the match, as opposed to the server's refusals. */
export type WatchMessage = Exclude<WatcherMessage, { readonly type: "error" }>;

/** The events of a {@link WatchClient} (TY503). */
export interface WatchClientEvents {
  /** A connection opened and said `hello`; `reconnect` after an earlier one opened. */
  readonly opened: { readonly reconnect: boolean };
  /** The welcome, a snapshot, an event or the presence. */
  readonly message: WatchMessage;
  /** An `error` frame: the server refused something this page did. */
  readonly refusal: Refusal;
  /** A frame that the schema or the mappers refused; it is never a message. */
  readonly invalidFrame: InvalidFrame;
}

/** What a {@link WatchClient} needs. */
export interface WatchClientOptions {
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
}

/**
 * The transport of a watcher (BG-67, BG-71, ADR-017): over the same {@link MatchLink} as
 * a player's, with the same `hello`, close codes and backoff, it reads every frame with
 * the generated `zWatcherMessage` schema. It has no `send`: a watcher says `hello` and
 * nothing else, so the page has no way to send a command, which the types and a test
 * prove (TY600).
 */
export class WatchClient {
  /** The connection's status, for `useStore`. */
  readonly store: ReadonlyStore<ConnectionState>;
  readonly #link: MatchLink;
  readonly #events = new TypedEmitter<WatchClientEvents>();

  constructor(options: WatchClientOptions) {
    this.#link = new MatchLink({
      url: options.url,
      socketFactory: options.socketFactory,
      scheduler: options.scheduler,
      lastSeq: options.lastSeq,
      renewSession: options.renewSession,
      ...(options.random === undefined ? {} : { random: options.random }),
      onOpen: (reconnect) => {
        this.#events.emit("opened", { reconnect });
      },
      onFrame: (text) => this.#onFrame(text),
      onRefused: () => {
        // Nothing is pending: a watcher sends no command.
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
  on<K extends keyof WatchClientEvents>(
    type: K,
    listener: (payload: WatchClientEvents[K]) => void,
    options?: ListenerOptions,
  ): () => void {
    return this.#events.on(type, listener, options);
  }

  /**
   * Connects, and stays connected until `signal` aborts or the server refuses for good
   * (4403, 4404, 4426, 4429, 1009).
   *
   * @param signal - Ends the connection when it aborts; nothing happens if it already has.
   * @throws Error when the client is already connected.
   */
  connect(signal: AbortSignal): void {
    this.#link.connect(signal);
  }

  /**
   * Says `hello` again with the last applied `seq`, so the server sends what was missed.
   *
   * @returns `true` when a socket was open to send it.
   */
  resync(): boolean {
    return this.#link.resync();
  }

  #onFrame(text: string): boolean {
    const frame = parseWatcherFrame(text);
    if (!frame.ok) {
      this.#events.emit("invalidFrame", { issues: frame.issues });
      return false;
    }
    const { message } = frame;
    if (message.type === "error") {
      this.#events.emit("refusal", {
        cmdId: message.cmdId,
        code: message.code,
        message: message.message,
      });
    } else {
      this.#events.emit("message", message);
    }
    return true;
  }
}
