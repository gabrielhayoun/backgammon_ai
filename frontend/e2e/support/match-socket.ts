import type { Page, WebSocketRoute } from "@playwright/test";

// A relay between the page and the real match socket (BG-30 spec Q005). The page opens
// `/ws/matches/<id>` as it always does, with its own cookie and Origin; `routeWebSocket`
// puts this relay between the page and the real server, which still decides everything.
// The relay forwards every frame both ways and records it, and can do the two things a
// browser cannot: lose a connection at a chosen moment, and send a frame twice. Nothing
// else is changed, so what the tests observe is what the server said.

/** The close code of a connection that dropped without a goodbye (RFC 6455, 1006). */
const ABNORMAL_CLOSURE = 1006;

/** A frame of the match socket, read as JSON. */
export interface Frame {
  /** Who sent it: the page, or the server. */
  readonly from: "page" | "server";
  /** The connection it travelled on, numbered from 1. */
  readonly connection: number;
  /** The frame's fields; `type` names the message. */
  readonly message: Readonly<Record<string, unknown>>;
}

/** An event of the match's log, as the server sent it. */
export interface LoggedEvent {
  readonly seq: number;
  /** The event's own fields: `type`, `side`, `dice` and so on. */
  readonly fields: Readonly<Record<string, unknown>>;
}

/** What the relay does to the next command of a type, once. */
type Plan =
  /** Sends the command, swallows its answer, and drops the connection. */
  | {
      readonly kind: "lose-the-ack";
      readonly type: string;
      /** Known once the command has been sent. */
      readonly cmdId: string | undefined;
    }
  /** Sends the command twice in a row, on the same connection. */
  | { readonly kind: "send-twice"; readonly type: string };

interface Connection {
  readonly number: number;
  readonly page: WebSocketRoute;
  readonly server: WebSocketRoute;
  closed: boolean;
}

function parse(message: string | Buffer): Record<string, unknown> {
  const text = typeof message === "string" ? message : message.toString("utf8");
  const value: unknown = JSON.parse(text);
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    throw new TypeError(`A frame of the match socket is not an object: ${text}`);
  }
  return Object.fromEntries(Object.entries(value));
}

/** The relay of one page's match sockets, and everything it saw. */
export class MatchSocketRelay {
  /**
   * Every frame, in the order it travelled: what the page sent, with a command that was
   * sent twice twice, and what the server sent, with a swallowed answer included.
   */
  readonly frames: Frame[] = [];
  #connections = 0;
  #current: Connection | undefined;
  #plan: Plan | undefined;

  private constructor() {
    // Use `MatchSocketRelay.attach`: the page's routes must exist before its first socket.
  }

  /**
   * Puts a relay between a page and its match sockets. Call it before the page opens a
   * match's room.
   *
   * @param page - A page that has not opened a match yet.
   * @returns The relay, recording from now on.
   */
  static async attach(page: Page): Promise<MatchSocketRelay> {
    const relay = new MatchSocketRelay();
    await page.routeWebSocket(/\/ws\/matches\//, (route) => {
      relay.#relay(route);
    });
    return relay;
  }

  /** How many connections the page has opened. */
  get connections(): number {
    return this.#connections;
  }

  /** Drops the current connection now, as a network failure would. */
  drop(): void {
    const connection = this.#current;
    if (connection === undefined || connection.closed) {
      return;
    }
    connection.closed = true;
    void connection.page.close({
      code: ABNORMAL_CLOSURE,
      reason: "dropped by the test",
    });
    void connection.server.close();
  }

  /**
   * Makes the next command of a type lose its answer: the relay sends the command to
   * the server, which applies it and answers, but the answer never reaches the page and
   * the connection drops. The page, which keeps a command until it is answered, sends
   * it again after it reconnects, with the same `cmd_id`.
   *
   * @param type - The command's type, such as `roll`.
   */
  loseTheAckOfTheNext(type: string): void {
    this.#plan = { kind: "lose-the-ack", type, cmdId: undefined };
  }

  /**
   * Makes the next command of a type travel twice, one frame after the other on the
   * same connection, with the same `cmd_id`.
   *
   * @param type - The command's type, such as `roll`.
   */
  sendTheNextTwice(type: string): void {
    this.#plan = { kind: "send-twice", type };
  }

  /**
   * Finds the frames of one message type.
   *
   * @param from - Who sent them.
   * @param type - The message's `type`, such as `ack`.
   * @returns The frames, in order.
   */
  framesOf(from: Frame["from"], type: string): readonly Frame[] {
    return this.frames.filter(
      (frame) => frame.from === from && frame.message.type === type,
    );
  }

  /**
   * Finds what the server answered to a command, by its id.
   *
   * @param cmdId - The command's `cmd_id`.
   * @returns The `ack` and `error` frames that carry it, in order.
   */
  answersTo(cmdId: unknown): readonly Frame[] {
    return this.frames.filter(
      (frame) =>
        frame.from === "server" &&
        (frame.message.type === "ack" || frame.message.type === "error") &&
        frame.message.cmd_id === cmdId,
    );
  }

  /**
   * Finds the events of the match's log that the server sent, once each.
   *
   * @param type - The event's `type`, such as `dice_rolled`.
   * @returns The events of that type, by `seq`, whichever connection delivered them.
   */
  eventsOf(type: string): readonly LoggedEvent[] {
    const bySeq = new Map<number, LoggedEvent>();
    for (const { message } of this.framesOf("server", "event")) {
      const { seq, event } = message;
      if (typeof seq === "number" && typeof event === "object" && event !== null) {
        const fields: Readonly<Record<string, unknown>> = Object.fromEntries(
          Object.entries(event),
        );
        if (fields.type === type) {
          bySeq.set(seq, { seq, fields });
        }
      }
    }
    return [...bySeq.values()];
  }

  #record(from: Frame["from"], connection: number, message: Frame["message"]): void {
    this.frames.push({ from, connection, message });
  }

  #relay(page: WebSocketRoute): void {
    const server = page.connectToServer();
    this.#connections += 1;
    const connection: Connection = {
      number: this.#connections,
      page,
      server,
      closed: false,
    };
    this.#current = connection;

    page.onMessage((raw) => {
      const message = parse(raw);
      this.#record("page", connection.number, message);
      const plan = this.#plan;
      server.send(raw);
      if (plan === undefined || plan.type !== message.type) {
        return;
      }
      if (plan.kind === "send-twice") {
        this.#plan = undefined;
        this.#record("page", connection.number, message);
        server.send(raw);
      } else {
        this.#plan = {
          kind: "lose-the-ack",
          type: plan.type,
          cmdId: String(message.cmd_id),
        };
      }
    });

    server.onMessage((raw) => {
      const message = parse(raw);
      this.#record("server", connection.number, message);
      const plan = this.#plan;
      const isTheAck =
        plan?.kind === "lose-the-ack" &&
        message.type === "ack" &&
        message.cmd_id === plan.cmdId;
      if (isTheAck) {
        this.#plan = undefined;
        this.drop();
        return;
      }
      page.send(raw);
    });

    // Either side closing ends the other, once.
    page.onClose(() => {
      connection.closed = true;
      void server.close();
    });
    server.onClose(() => {
      if (!connection.closed) {
        connection.closed = true;
        void page.close();
      }
    });
  }
}
