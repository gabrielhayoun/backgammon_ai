import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  guestSessionHandler,
  historyHandler,
  refusalHandler,
  replayHandler,
  setupMockApi,
  TEST_ORIGIN,
} from "../../test/mock-api";
import {
  FINISHED_REPLAY,
  HISTORY_PAGE,
  historyPages,
  replayInProgress,
} from "../../test/replay-fixtures";
import { createApiClient } from "./api-client";
import { ApiError } from "./api-error";
import {
  HISTORY_PAGE_SIZE,
  loadHistoryPage,
  loadReplayAsGuest,
  MAX_REPLAY_PAGES,
  REPLAY_PAGE_SIZE,
} from "./history";
import { toMatchId } from "./wire-ids";

const MATCH = toMatchId("m-01a2a7ec");

const api = setupMockApi(guestSessionHandler());

function clients() {
  return {
    queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } }),
    apiClient: createApiClient(TEST_ORIGIN),
  };
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise;
  } catch (error) {
    if (error instanceof ApiError) {
      return error;
    }
    throw error;
  }
  throw new Error("Expected the call to fail.");
}

describe("loadHistoryPage", () => {
  it("asks for the first page as the guest, and maps it", async () => {
    api.server.use(historyHandler(historyPages(HISTORY_PAGE.matches, 3)));
    const { queryClient, apiClient } = clients();

    const page = await loadHistoryPage(queryClient, apiClient, null);

    expect(page.matches.map((match) => match.matchId)).toEqual([
      "m-5d2b9c10",
      "m-3f6a81e4",
      "m-01a2a7ec",
    ]);
    expect(page.nextCursor).toBeNull();
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "GET /api/v1/me/matches",
    ]);
    const url = new URL(api.requests[1]?.url ?? "");
    expect(url.searchParams.get("limit")).toBe(String(HISTORY_PAGE_SIZE));
    expect(url.searchParams.has("cursor")).toBe(false);
  });

  it("sends the cursor of the page before to get the next one", async () => {
    api.server.use(historyHandler(historyPages(HISTORY_PAGE.matches, 2)));
    const { queryClient, apiClient } = clients();

    const first = await loadHistoryPage(queryClient, apiClient, null);
    const second = await loadHistoryPage(queryClient, apiClient, first.nextCursor);

    expect(first.matches).toHaveLength(2);
    expect(first.nextCursor).toBe("page-2");
    expect(second.matches.map((match) => match.matchId)).toEqual(["m-01a2a7ec"]);
    expect(second.nextCursor).toBeNull();
  });

  it("renews the guest once when the server no longer knows the session", async () => {
    api.server.use(
      refusalHandler("get", "/api/v1/me/matches", 401, "NOT_AUTHENTICATED", {
        once: true,
      }),
      historyHandler([{ cursor: null, page: { matches: [], next_cursor: null } }]),
    );
    const { queryClient, apiClient } = clients();

    const page = await loadHistoryPage(queryClient, apiClient, null);

    expect(page).toEqual({ matches: [], nextCursor: null });
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "GET /api/v1/me/matches",
      "POST /api/v1/guest-sessions",
      "GET /api/v1/me/matches",
    ]);
  });

  it("fails with an ApiError when a line is not a valid match", async () => {
    api.server.use(
      historyHandler([
        {
          cursor: null,
          page: {
            matches: HISTORY_PAGE.matches.map((match) => ({ ...match, winner: null })),
            next_cursor: null,
          },
        },
      ]),
    );
    const { queryClient, apiClient } = clients();

    const error = await failure(loadHistoryPage(queryClient, apiClient, null));

    expect(error.failure.kind).toBe("invalid-response");
  });
});

describe("loadReplayAsGuest", () => {
  it("reads a match that fits in one page", async () => {
    api.server.use(replayHandler(FINISHED_REPLAY));
    const { queryClient, apiClient } = clients();

    const { me, value } = await loadReplayAsGuest(queryClient, apiClient, MATCH);

    expect(me.id).toBe("u-alice");
    expect(value.matchId).toBe(MATCH);
    expect(value.status).toBe("finished");
    expect(value.version).toBe(23);
    expect(value.frames).toHaveLength(23);
    expect(value.frames.map((frame) => frame.seq)).toEqual(
      Array.from({ length: 23 }, (_, index) => index + 1),
    );
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "GET /api/v1/matches/m-01a2a7ec/replay",
    ]);
    const url = new URL(api.requests[1]?.url ?? "");
    expect(url.searchParams.get("after")).toBe("0");
    expect(url.searchParams.get("limit")).toBe(String(REPLAY_PAGE_SIZE));
  });

  it("reads every page of a long match, asking after the last frame it has", async () => {
    // The handler pages by the limit asked, so a small page of this replay stands in
    // for a log that is longer than the server's page.
    api.server.use(
      http.get("/api/v1/matches/:matchId/replay", ({ request }) => {
        const after = Number(new URL(request.url).searchParams.get("after"));
        const frames = FINISHED_REPLAY.frames.slice(after, after + 10);
        const last = frames.at(-1);
        return HttpResponse.json({
          ...FINISHED_REPLAY,
          frames,
          next_after: last !== undefined && last.seq < 23 ? last.seq : null,
        });
      }),
    );
    const { queryClient, apiClient } = clients();

    const { value } = await loadReplayAsGuest(queryClient, apiClient, MATCH);

    expect(value.frames).toHaveLength(23);
    expect(
      api.requests
        .slice(1)
        .map((request) => new URL(request.url).searchParams.get("after")),
    ).toEqual(["0", "10", "20"]);
  });

  it("shows a match in progress as far as it goes", async () => {
    api.server.use(replayHandler(replayInProgress(7)));
    const { queryClient, apiClient } = clients();

    const { value } = await loadReplayAsGuest(queryClient, apiClient, MATCH);

    expect(value.status).toBe("in_progress");
    expect(value.frames).toHaveLength(7);
  });

  it("refuses a replay whose frames are not as many as its version", async () => {
    api.server.use(replayHandler({ ...FINISHED_REPLAY, version: 30 }));
    const { queryClient, apiClient } = clients();

    const error = await failure(loadReplayAsGuest(queryClient, apiClient, MATCH));

    expect(error.failure.kind).toBe("invalid-response");
  });

  it("refuses a page that does not start after the one asked", async () => {
    api.server.use(
      http.get("/api/v1/matches/:matchId/replay", () =>
        HttpResponse.json({
          ...FINISHED_REPLAY,
          frames: FINISHED_REPLAY.frames.slice(3, 8),
          next_after: null,
        }),
      ),
    );
    const { queryClient, apiClient } = clients();

    const error = await failure(loadReplayAsGuest(queryClient, apiClient, MATCH));

    expect(error.failure.kind).toBe("invalid-response");
  });

  it("stops after a page limit, so that a faulty server cannot make it loop", async () => {
    let asked = 0;
    api.server.use(
      http.get("/api/v1/matches/:matchId/replay", ({ request }) => {
        asked += 1;
        const after = Number(new URL(request.url).searchParams.get("after"));
        const frame = { ...FINISHED_REPLAY.frames[0] };
        return HttpResponse.json({
          ...FINISHED_REPLAY,
          version: 1_000_000,
          frames: [{ ...frame, seq: after + 1 }],
          next_after: after + 1,
        });
      }),
    );
    const { queryClient, apiClient } = clients();

    const error = await failure(loadReplayAsGuest(queryClient, apiClient, MATCH));

    expect(error.failure.kind).toBe("invalid-response");
    expect(asked).toBe(MAX_REPLAY_PAGES);
  });

  it.each([
    { status: 403, code: "FORBIDDEN" },
    { status: 404, code: "NOT_FOUND" },
  ] as const)("fails with $code when the server refuses", async ({ status, code }) => {
    api.server.use(
      refusalHandler("get", "/api/v1/matches/:matchId/replay", status, code),
    );
    const { queryClient, apiClient } = clients();

    const error = await failure(loadReplayAsGuest(queryClient, apiClient, MATCH));

    expect(error.failure).toMatchObject({ kind: "refused", code });
  });

  it("renews the guest once when the session is unknown, then replays", async () => {
    api.server.use(
      refusalHandler(
        "get",
        "/api/v1/matches/:matchId/replay",
        401,
        "NOT_AUTHENTICATED",
        {
          once: true,
        },
      ),
      replayHandler(FINISHED_REPLAY),
    );
    const { queryClient, apiClient } = clients();

    const { value } = await loadReplayAsGuest(queryClient, apiClient, MATCH);

    expect(value.frames).toHaveLength(23);
    expect(api.calls().filter((call) => call.startsWith("POST"))).toHaveLength(2);
  });
});
