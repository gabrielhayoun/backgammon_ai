/**
 * The match socket as `WsClient` sees it: a factory that opens a connection and reports
 * its open, its text frames and its close to handlers, and a connection that sends text
 * and closes. The browser's `WebSocket` is wrapped once here; tests pass a fake factory
 * instead (TY604), so no test opens a real socket.
 *
 * @packageDocumentation
 */

import type { MatchId } from "../api/wire-ids";

/** What a connection reports. */
export interface SocketHandlers {
  /** The connection is open. */
  readonly onOpen: () => void;
  /** A frame arrived; a binary frame arrives as empty text, which no parser accepts. */
  readonly onMessage: (text: string) => void;
  /** The connection closed, with the close code and reason the browser reported. */
  readonly onClose: (code: number, reason: string) => void;
}

/** One connection to the match's socket. */
export interface MatchSocket {
  /** Sends one text frame. */
  readonly send: (text: string) => void;
  /** Closes the connection with a code and a short reason. */
  readonly close: (code: number, reason: string) => void;
}

/** Opens a connection to a URL and reports its life to the handlers. */
export type SocketFactory = (url: string, handlers: SocketHandlers) => MatchSocket;

/** The part of the browser's `WebSocket` the factory uses. */
export interface WebSocketLike {
  onopen: ((event: Event) => void) | null;
  onmessage: ((event: MessageEvent) => void) | null;
  onclose: ((event: CloseEvent) => void) | null;
  send(data: string): void;
  close(code: number, reason: string): void;
}

/** A class that opens a {@link WebSocketLike}, such as the browser's `WebSocket`. */
export type WebSocketClass = new (url: string) => WebSocketLike;

/**
 * Creates the factory of browser sockets.
 *
 * @param WebSocketImpl - The `WebSocket` class; the browser's when left out.
 * @returns A factory that opens a `WebSocket` and forwards its events to the handlers.
 */
export function createBrowserSocketFactory(
  WebSocketImpl: WebSocketClass = WebSocket,
): SocketFactory {
  return (url, handlers) => {
    const socket = new WebSocketImpl(url);
    socket.onopen = () => {
      handlers.onOpen();
    };
    socket.onmessage = (event) => {
      const data: unknown = event.data;
      handlers.onMessage(typeof data === "string" ? data : "");
    };
    socket.onclose = (event) => {
      handlers.onClose(event.code, event.reason);
    };
    return {
      send: (text) => {
        socket.send(text);
      },
      close: (code, reason) => {
        socket.close(code, reason);
      },
    };
  };
}

/** Where the page is served from: the parts of `window.location` the URL needs. */
export interface PageLocation {
  /** `http:` or `https:`. */
  readonly protocol: string;
  /** The host and port, such as `localhost:3000`. */
  readonly host: string;
}

/**
 * The URL of a match's socket, on the page's own host, so the browser sends the session
 * cookie and the dev server's proxy forwards it.
 *
 * @param location - The page's location.
 * @param matchId - The match.
 * @returns `wss://<host>/ws/matches/<id>` on an HTTPS page, `ws://…` otherwise.
 */
export function matchSocketUrl(location: PageLocation, matchId: MatchId): string {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${location.host}/ws/matches/${encodeURIComponent(matchId)}`;
}
