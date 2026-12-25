import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import {
  guestSessionHandler,
  loadMatchHandler,
  networkErrorHandler,
  refusalHandler,
  setupMockApi,
  startMatchHandler,
  TEST_ORIGIN,
} from "../../test/mock-api";
import { newMatchSnapshot } from "../../test/protocol-frames";
import { createApiClient } from "./api-client";
import { ApiError } from "./api-error";
import {
  ensureGuest,
  loadMatchAsGuest,
  renewGuest,
  startMatchAsGuest,
} from "./guest-session";
import { toMatchId } from "./wire-ids";

const api = setupMockApi(
  guestSessionHandler(),
  startMatchHandler(newMatchSnapshot(1, "m-42")),
  loadMatchHandler(newMatchSnapshot(9, "m-42")),
);

const AGAINST_RANDOM = {
  opponent: "random",
  format: { type: "match", length: 5 },
  difficulty: null,
} as const;
const BOB = { id: "u-bob", display_name: "Guest B0B0", kind: "guest" } as const;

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

describe("the guest session", () => {
  it("is created once, on first use, then read from the cache", async () => {
    const { queryClient, apiClient } = clients();

    const first = await ensureGuest(queryClient, apiClient);
    const second = await ensureGuest(queryClient, apiClient);

    expect(first).toEqual({ id: "u-alice", displayName: "Alice", kind: "guest" });
    expect(second).toBe(first);
    expect(api.calls()).toEqual(["POST /api/v1/guest-sessions"]);
  });

  it("is renewed with a new request, and the new user replaces the old one", async () => {
    const { queryClient, apiClient } = clients();
    await ensureGuest(queryClient, apiClient);
    api.server.use(guestSessionHandler(BOB));

    const renewed = await renewGuest(queryClient, apiClient);

    expect(renewed.id).toBe("u-bob");
    expect(await ensureGuest(queryClient, apiClient)).toEqual(renewed);
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "POST /api/v1/guest-sessions",
    ]);
  });

  it("fails to renew with an ApiError when the API cannot be reached", async () => {
    const { queryClient, apiClient } = clients();
    await ensureGuest(queryClient, apiClient);
    api.server.use(networkErrorHandler("post", "/api/v1/guest-sessions"));

    const error = await failure(renewGuest(queryClient, apiClient));

    expect(error.failure).toEqual({ kind: "unreachable" });
  });

  it("fails with an ApiError when the API cannot be reached", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(networkErrorHandler("post", "/api/v1/guest-sessions"));

    const error = await failure(ensureGuest(queryClient, apiClient));

    expect(error.failure).toEqual({ kind: "unreachable" });
  });
});

describe("starting a match as a guest", () => {
  it("creates the guest, then the match, and returns its snapshot", async () => {
    const { queryClient, apiClient } = clients();

    const snapshot = await startMatchAsGuest(queryClient, apiClient, AGAINST_RANDOM);

    expect(snapshot).toMatchObject({ matchId: "m-42", seq: 1 });
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
    ]);
    expect(await api.requests[1]?.json()).toEqual(AGAINST_RANDOM);
  });

  it("renews an expired session and tries once more", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(
      refusalHandler("post", "/api/v1/matches", 401, "NOT_AUTHENTICATED", {
        once: true,
      }),
    );

    const snapshot = await startMatchAsGuest(queryClient, apiClient, AGAINST_RANDOM);

    expect(snapshot.matchId).toBe("m-42");
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
      "POST /api/v1/guest-sessions",
      "POST /api/v1/matches",
    ]);
  });

  it("gives up after one renewal", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(refusalHandler("post", "/api/v1/matches", 401, "NOT_AUTHENTICATED"));

    const error = await failure(
      startMatchAsGuest(queryClient, apiClient, AGAINST_RANDOM),
    );

    expect(error.failure).toMatchObject({ kind: "refused", code: "NOT_AUTHENTICATED" });
    expect(api.calls()).toHaveLength(4);
  });

  it("does not renew the session for another refusal", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(refusalHandler("post", "/api/v1/matches", 403, "FORBIDDEN"));

    const error = await failure(
      startMatchAsGuest(queryClient, apiClient, AGAINST_RANDOM),
    );

    expect(error.failure).toMatchObject({ kind: "refused", code: "FORBIDDEN" });
    expect(api.calls()).toHaveLength(2);
  });

  it("calls an answer the contract does not describe an invalid response", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(
      http.post("/api/v1/matches", () =>
        HttpResponse.json({ match_id: "m-42" }, { status: 201 }),
      ),
    );

    const error = await failure(
      startMatchAsGuest(queryClient, apiClient, AGAINST_RANDOM),
    );

    expect(error.failure).toEqual({ kind: "invalid-response" });
  });

  it("calls a dropped network unreachable", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(networkErrorHandler("post", "/api/v1/matches"));

    const error = await failure(
      startMatchAsGuest(queryClient, apiClient, AGAINST_RANDOM),
    );

    expect(error.failure).toEqual({ kind: "unreachable" });
  });
});

describe("loading a match as a guest", () => {
  it("returns the guest and the match's snapshot", async () => {
    const { queryClient, apiClient } = clients();

    const { me, value } = await loadMatchAsGuest(
      queryClient,
      apiClient,
      toMatchId("m-42"),
    );

    expect(me.id).toBe("u-alice");
    expect(value).toMatchObject({ matchId: "m-42", seq: 9 });
    expect(api.calls()).toEqual([
      "POST /api/v1/guest-sessions",
      "GET /api/v1/matches/m-42",
    ]);
  });

  it("returns the renewed guest after an expired session", async () => {
    const { queryClient, apiClient } = clients();
    api.server.use(
      refusalHandler("get", "/api/v1/matches/:matchId", 401, "NOT_AUTHENTICATED", {
        once: true,
      }),
    );
    await ensureGuest(queryClient, apiClient);
    api.server.use(guestSessionHandler(BOB));

    const { me } = await loadMatchAsGuest(queryClient, apiClient, toMatchId("m-42"));

    expect(me.id).toBe("u-bob");
  });

  it.each([
    { status: 404, code: "NOT_FOUND" },
    { status: 403, code: "FORBIDDEN" },
  ] as const)("fails with $code", async ({ status, code }) => {
    const { queryClient, apiClient } = clients();
    api.server.use(refusalHandler("get", "/api/v1/matches/:matchId", status, code));

    const error = await failure(
      loadMatchAsGuest(queryClient, apiClient, toMatchId("m-42")),
    );

    expect(error.failure).toMatchObject({ kind: "refused", code });
  });
});
