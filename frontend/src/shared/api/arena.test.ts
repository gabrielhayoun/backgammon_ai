import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  EXHIBITION_ID,
  exhibition,
  exhibitions,
  finishedExhibition,
} from "../../test/arena-fixtures";
import {
  exhibitionsHandler,
  guestSessionHandler,
  networkErrorHandler,
  refusalHandler,
  setupMockApi,
  startExhibitionHandler,
  TEST_ORIGIN,
} from "../../test/mock-api";
import { createApiClient } from "./api-client";
import {
  EXHIBITIONS_KEY,
  exhibitionsQueryOptions,
  loadExhibitions,
  startExhibitionAsGuest,
} from "./arena";

const mock = setupMockApi(
  guestSessionHandler(),
  exhibitionsHandler(exhibitions(exhibition(), finishedExhibition())),
  startExhibitionHandler(exhibition()),
);
const api = createApiClient(TEST_ORIGIN);

const REQUEST = {
  white: "bot-claude-opus-5-5",
  black: "bot-td-1ply",
  format: { type: "match", length: 3 },
  white_difficulty: "hard",
  black_difficulty: null,
} as const;

describe("loadExhibitions", () => {
  it("reads the list as the guest, as domain values", async () => {
    const list = await loadExhibitions(new QueryClient(), api);

    expect(list.map((entry) => entry.matchId)).toEqual([EXHIBITION_ID, "m-01a2a7ef"]);
    expect(mock.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "GET /api/v1/arena/matches",
    ]);
  });

  it("starts a new guest session once, when the server no longer knows it", async () => {
    mock.server.use(
      refusalHandler("get", "/api/v1/arena/matches", 401, "NOT_AUTHENTICATED", {
        once: true,
      }),
    );

    const list = await loadExhibitions(new QueryClient(), api);

    expect(list).toHaveLength(2);
    expect(mock.calls().filter((call) => call.startsWith("POST"))).toHaveLength(2);
  });

  it("says that the server cannot be reached", async () => {
    mock.server.use(networkErrorHandler("get", "/api/v1/arena/matches"));

    await expect(loadExhibitions(new QueryClient(), api)).rejects.toMatchObject({
      failure: { kind: "unreachable" },
    });
  });

  it("refuses a line the contract does not describe", async () => {
    mock.server.use(
      http.get("/api/v1/arena/matches", () =>
        HttpResponse.json({ matches: [exhibition({ winner: "white" })] }),
      ),
    );

    await expect(loadExhibitions(new QueryClient(), api)).rejects.toMatchObject({
      failure: { kind: "invalid-response" },
    });
  });
});

describe("exhibitionsQueryOptions", () => {
  it("refreshes every five seconds by default, or as told, and never retries", () => {
    const options = exhibitionsQueryOptions(new QueryClient(), api);
    const quick = exhibitionsQueryOptions(new QueryClient(), api, 50);

    expect(options.queryKey).toEqual(EXHIBITIONS_KEY);
    expect(options.refetchInterval).toBe(5000);
    expect(quick.refetchInterval).toBe(50);
    expect(options.retry).toBe(false);
  });
});

describe("startExhibitionAsGuest", () => {
  it("posts the two bots, the format and the levels, and returns the exhibition", async () => {
    const started = await startExhibitionAsGuest(new QueryClient(), api, REQUEST);

    expect(started).toMatchObject({ matchId: EXHIBITION_ID, status: "in_progress" });
    const post = mock.requests.find(
      (request) => request.url.endsWith("/arena/matches") && request.method === "POST",
    );
    expect(await post?.json()).toEqual(REQUEST);
  });

  it.each(["BOT_UNAVAILABLE", "LIMIT_REACHED"] as const)(
    "says the refusal %s",
    async (code) => {
      mock.server.use(refusalHandler("post", "/api/v1/arena/matches", 409, code));

      await expect(
        startExhibitionAsGuest(new QueryClient(), api, REQUEST),
      ).rejects.toMatchObject({ failure: { kind: "refused", code } });
    },
  );
});
