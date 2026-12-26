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

import type {
  BotCatalogue,
  ErrorCode,
  ExhibitionSummary,
  Exhibitions,
} from "../shared/api/generated/types.gen";
import { GUEST_ALICE, type WireSnapshot } from "./protocol-frames";
import type { WireHistory, WireReplay } from "./replay-fixtures";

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

/** `GET /api/v1/bots` answers the catalogue (BG-68). */
export function catalogueHandler(catalogue: BotCatalogue): HttpHandler {
  return http.get("/api/v1/bots", () => HttpResponse.json(catalogue));
}

/** `GET /api/v1/arena/matches` answers the list of exhibitions (BG-71). */
export function exhibitionsHandler(list: Exhibitions): HttpHandler {
  return http.get("/api/v1/arena/matches", () => HttpResponse.json(list));
}

/** `POST /api/v1/arena/matches` answers 201 with the new exhibition (BG-71). */
export function startExhibitionHandler(summary: ExhibitionSummary): HttpHandler {
  return http.post("/api/v1/arena/matches", () =>
    HttpResponse.json(summary, {
      status: 201,
      headers: { Location: `/api/v1/matches/${summary.match_id}` },
    }),
  );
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
 * `GET /api/v1/matches/{id}/replay` serves a replay in pages, as the API does: the frames
 * after `after`, at most `limit` of them, and `next_after` while more follow.
 *
 * @param replay - The whole replay; its `frames` are what is paged.
 */
export function replayHandler(replay: WireReplay): HttpHandler {
  return http.get("/api/v1/matches/:matchId/replay", ({ request }) => {
    const url = new URL(request.url);
    const after = Number(url.searchParams.get("after") ?? "0");
    const limit = Number(url.searchParams.get("limit") ?? "250");
    const frames = replay.frames.filter((frame) => frame.seq > after).slice(0, limit);
    const last = frames.at(-1);
    const more = last !== undefined && last.seq < replay.version;
    return HttpResponse.json({
      ...replay,
      frames,
      next_after: more ? last.seq : null,
    });
  });
}

/**
 * `GET /api/v1/me/matches` serves the pages of a history: the first when the request has
 * no `cursor`, the page that follows the one whose `next_cursor` it sends otherwise.
 *
 * @param pages - The pages in order, each with the cursor that asks for it.
 */
export function historyHandler(
  pages: readonly { readonly cursor: string | null; readonly page: WireHistory }[],
): HttpHandler {
  return http.get("/api/v1/me/matches", ({ request }) => {
    const cursor = new URL(request.url).searchParams.get("cursor");
    const found = pages.find((candidate) => candidate.cursor === cursor);
    return found === undefined
      ? HttpResponse.json(
          { code: "INVALID_MESSAGE", message: "the cursor is not one this API gave" },
          { status: 422 },
        )
      : HttpResponse.json(found.page);
  });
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
