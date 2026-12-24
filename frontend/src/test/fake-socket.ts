/**
 * The match socket's network edge, faked for tests (TY604, TY741): a factory that records
 * every connection a `WsClient` opens, and connections that record the frames the client
 * sends and let a test open them, deliver frames and close them with a code, as a server
 * or a network would.
 */

import type { MatchSocket, SocketFactory, SocketHandlers } from "../shared/ws/socket";

/** A frame the client sent, decoded, with its `type`. */
export interface SentFrame {
  readonly type: string;
  readonly [field: string]: unknown;
}

function decodeFrame(text: string): SentFrame {
  const value: unknown = JSON.parse(text);
  if (
    typeof value !== "object" ||
    value === null ||
    !("type" in value) ||
    typeof value.type !== "string"
  ) {
    throw new TypeError(`The client sent a frame without a type: ${text}`);
  }
  return { ...value, type: value.type };
}

/** One connection the client opened. */
export class FakeConnection implements MatchSocket {
  /** The URL the client opened. */
  readonly url: string;
  /** Every frame the client sent on this connection, decoded, in order. */
  readonly sent: SentFrame[] = [];
  /** How the client closed the connection, if it did. */
  closedByClient: { readonly code: number; readonly reason: string } | undefined;
  readonly #handlers: SocketHandlers;

  constructor(url: string, handlers: SocketHandlers) {
    this.url = url;
    this.#handlers = handlers;
  }

  readonly send = (text: string): void => {
    this.sent.push(decodeFrame(text));
  };

  readonly close = (code: number, reason: string): void => {
    this.closedByClient = { code, reason };
  };

  /** The frames of one type the client sent, in order. */
  sentOfType(type: string): readonly SentFrame[] {
    return this.sent.filter((frame) => frame.type === type);
  }

  /** The server accepts the connection. */
  open(): void {
    this.#handlers.onOpen();
  }

  /** The server sends a message, written as JSON. */
  deliver(message: unknown): void {
    this.#handlers.onMessage(JSON.stringify(message));
  }

  /** The server sends a text frame as it is. */
  deliverText(text: string): void {
    this.#handlers.onMessage(text);
  }

  /** The server or the network closes the connection. */
  drop(code: number, reason = ""): void {
    this.#handlers.onClose(code, reason);
  }
}

/** Records the connections that a client opens through {@link factory}. */
export class FakeSocketServer {
  /** Every connection, oldest first. */
  readonly connections: FakeConnection[] = [];

  /** The factory to give the client. */
  readonly factory: SocketFactory = (url, handlers) => {
    const connection = new FakeConnection(url, handlers);
    this.connections.push(connection);
    return connection;
  };

  /** The newest connection. */
  get last(): FakeConnection {
    const connection = this.connections.at(-1);
    if (connection === undefined) {
      throw new Error("The client has opened no connection.");
    }
    return connection;
  }

  /**
   * Opens the newest connection, as a server that accepts it.
   *
   * @returns The connection.
   */
  accept(): FakeConnection {
    const connection = this.last;
    connection.open();
    return connection;
  }
}
