/**
 * The REST API's network edge, mocked with MSW (TY741): a test file calls
 * {@link setupMockApi} once, with the handlers every test starts from, and changes them
 * with `server.use`. Unhandled requests fail the test, and every request is recorded.
 * Paths are relative: MSW resolves them against the page's origin, which jsdom sets to
 * `http://localhost:3000`, the origin the app's API client is bound to.
 */

import { type HttpHandler, http, HttpResponse } from "msw";
import { type SetupServer, setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll } from "vitest";

import type { ErrorCode } from "../shared/api/generated/types.gen";
import { GUEST_ALICE, type WireSnapshot } from "./protocol-frames";

/** The origin of the pages jsdom renders, and of the API in tests. */
export const TEST_ORIGIN = "http://localhost:3000";

/** The mocked API of a test file. */
export interface MockApi {
  readonly server: SetupServer;
  /** Every request so far in the current test, cloned, in order. */
  readonly requests: readonly Request[];
  /** The requests so far as `METHOD /path`, such as `POST /api/v1/matches`. */
  readonly calls: () => readonly string[];
}

/**
 * Starts MSW for the test file: listening before the tests, reset after each, closed at
 * the end.
 *
 * @param handlers - The handlers each test starts with.
 * @returns The server, and the requests it received.
 */
export function setupMockApi(...handlers: HttpHandler[]): MockApi {
  const server = setupServer(...handlers);
  const requests: Request[] = [];
  server.events.on("request:start", ({ request }) => {
    requests.push(request.clone());
  });
  beforeAll(() => {
    server.listen({ onUnhandledRequest: "error" });
  });
  afterEach(() => {
    server.resetHandlers();
    requests.length = 0;
  });
  afterAll(() => {
    server.close();
  });
  return {
    server,
    requests,
    calls: () =>
      requests.map((request) => `${request.method} ${new URL(request.url).pathname}`),
  };
}

/** `POST /api/v1/guest-sessions` answers a guest, 201 (new) or 200 (existing). */
export function guestSessionHandler(user = GUEST_ALICE, status = 201): HttpHandler {
  return http.post("/api/v1/guest-sessions", () => HttpResponse.json(user, { status }));
}

/** `POST /api/v1/matches` answers 201 with a snapshot. */
export function startMatchHandler(snapshot: WireSnapshot): HttpHandler {
  return http.post("/api/v1/matches", () =>
    HttpResponse.json(snapshot, {
      status: 201,
      headers: { Location: `/api/v1/matches/${snapshot.match_id}` },
    }),
  );
}

/** `GET /api/v1/matches/{id}` answers 200 with a snapshot. */
export function loadMatchHandler(snapshot: WireSnapshot): HttpHandler {
  return http.get("/api/v1/matches/:matchId", () => HttpResponse.json(snapshot));
}

/**
 * A route that refuses with an `ErrorResponse`.
 *
 * @param method - `get` or `post`.
 * @param path - The route, such as `/api/v1/matches`.
 * @param status - The HTTP status.
 * @param code - The error code.
 * @param options - `once` to refuse only the first request.
 * @returns The handler.
 */
export function refusalHandler(
  method: "get" | "post",
  path: string,
  status: number,
  code: ErrorCode,
  options: { readonly once?: boolean } = {},
): HttpHandler {
  return http[method](
    path,
    () => HttpResponse.json({ code, message: `refused: ${code}` }, { status }),
    { once: options.once ?? false },
  );
}

/** A route whose request fails like a dropped network. */
export function networkErrorHandler(method: "get" | "post", path: string): HttpHandler {
  return http[method](path, () => HttpResponse.error());
}
