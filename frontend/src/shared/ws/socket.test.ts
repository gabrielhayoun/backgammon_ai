import { describe, expect, it } from "vitest";

import { toMatchId } from "../api";
import {
  createBrowserSocketFactory,
  matchSocketUrl,
  type SocketHandlers,
  type WebSocketLike,
} from "./socket";

/** A stand-in for the browser's WebSocket class: the socket's I/O edge (TY604). */
class FakeWebSocket implements WebSocketLike {
  static readonly created: FakeWebSocket[] = [];
  readonly url: string;
  readonly sent: string[] = [];
  closedWith: readonly [number, string] | undefined;
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;

  constructor(url: string) {
    this.url = url;
    FakeWebSocket.created.push(this);
  }

  send(data: string): void {
    this.sent.push(data);
  }

  close(code: number, reason: string): void {
    this.closedWith = [code, reason];
  }
}

function recordingHandlers(): {
  readonly heard: string[];
  readonly handlers: SocketHandlers;
} {
  const heard: string[] = [];
  return {
    heard,
    handlers: {
      onOpen: () => heard.push("open"),
      onMessage: (text) => heard.push(`message ${text}`),
      onClose: (code, reason) => heard.push(`close ${String(code)} ${reason}`),
    },
  };
}

describe("createBrowserSocketFactory", () => {
  it("opens a WebSocket on the URL and forwards its open, text frames and close", () => {
    const factory = createBrowserSocketFactory(FakeWebSocket);
    const { heard, handlers } = recordingHandlers();

    factory("ws://localhost:3000/ws/matches/m-1", handlers);
    const socket = FakeWebSocket.created.at(-1);
    socket?.onopen?.(new Event("open"));
    socket?.onmessage?.(new MessageEvent("message", { data: '{"type":"presence"}' }));
    socket?.onclose?.(
      new CloseEvent("close", { code: 1012, reason: "server stopping" }),
    );

    expect(socket?.url).toBe("ws://localhost:3000/ws/matches/m-1");
    expect(heard).toEqual([
      "open",
      'message {"type":"presence"}',
      "close 1012 server stopping",
    ]);
  });

  it("hands a binary frame on as empty text, which no parser accepts", () => {
    const factory = createBrowserSocketFactory(FakeWebSocket);
    const { heard, handlers } = recordingHandlers();

    factory("ws://localhost/ws/matches/m-1", handlers);
    FakeWebSocket.created
      .at(-1)
      ?.onmessage?.(new MessageEvent("message", { data: new ArrayBuffer(4) }));

    expect(heard).toEqual(["message "]);
  });

  it("sends text and closes with a code and a reason", () => {
    const factory = createBrowserSocketFactory(FakeWebSocket);

    const socket = factory(
      "ws://localhost/ws/matches/m-1",
      recordingHandlers().handlers,
    );
    socket.send('{"type":"hello"}');
    socket.close(1000, "left the match");

    const browserSocket = FakeWebSocket.created.at(-1);
    expect(browserSocket?.sent).toEqual(['{"type":"hello"}']);
    expect(browserSocket?.closedWith).toEqual([1000, "left the match"]);
  });

  it("uses the browser's WebSocket when given no class", () => {
    expect(typeof createBrowserSocketFactory()).toBe("function");
  });
});

describe("matchSocketUrl", () => {
  it.each([
    {
      protocol: "http:",
      host: "localhost:3000",
      url: "ws://localhost:3000/ws/matches/m-1",
    },
    {
      protocol: "https:",
      host: "play.example.com",
      url: "wss://play.example.com/ws/matches/m-1",
    },
  ])(
    "uses $protocol's socket scheme and the page's host",
    ({ protocol, host, url }) => {
      expect(matchSocketUrl({ protocol, host }, toMatchId("m-1"))).toBe(url);
    },
  );
});
