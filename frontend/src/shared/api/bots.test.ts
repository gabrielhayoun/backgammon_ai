import { QueryClient } from "@tanstack/react-query";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { claudeCatalogue, ladderCatalogue } from "../../test/bot-catalogue";
import {
  catalogueHandler,
  networkErrorHandler,
  setupMockApi,
  TEST_ORIGIN,
} from "../../test/mock-api";
import { ApiError } from "./api-error";
import { createApiClient } from "./api-client";
import { BOT_CATALOGUE_KEY, botCatalogueOptions, loadBotCatalogue } from "./bots";

const mock = setupMockApi(catalogueHandler(claudeCatalogue()));
const api = createApiClient(TEST_ORIGIN);

describe("loadBotCatalogue", () => {
  it("reads the catalogue without a session, as domain values", async () => {
    const catalogue = await loadBotCatalogue(api);

    expect(catalogue.bots).toHaveLength(7);
    expect(catalogue.bots.at(-1)).toMatchObject({
      id: "bot-claude-opus-5-5",
      defaultDifficulty: "hard",
    });
    expect(mock.calls()).toEqual(["GET /api/v1/bots"]);
  });

  it("says that the server cannot be reached", async () => {
    mock.server.use(networkErrorHandler("get", "/api/v1/bots"));

    await expect(loadBotCatalogue(api)).rejects.toMatchObject({
      failure: { kind: "unreachable" },
    });
  });

  it("refuses an answer the contract does not describe", async () => {
    mock.server.use(http.get("/api/v1/bots", () => HttpResponse.json({ bots: 3 })));

    await expect(loadBotCatalogue(api)).rejects.toMatchObject({
      failure: { kind: "invalid-response" },
    });
  });

  it("refuses a list that is not in the order of its rungs", async () => {
    const wire = ladderCatalogue();
    mock.server.use(catalogueHandler({ ...wire, bots: [...wire.bots].reverse() }));

    const failure: unknown = await loadBotCatalogue(api).catch(
      (error: unknown) => error,
    );

    expect(failure).toBeInstanceOf(ApiError);
    expect(failure).toMatchObject({ failure: { kind: "invalid-response" } });
  });
});

describe("botCatalogueOptions", () => {
  it("keys the catalogue, asks again on each visit and never retries", async () => {
    const options = botCatalogueOptions(api);

    expect(options.queryKey).toEqual(BOT_CATALOGUE_KEY);
    expect(options.retry).toBe(false);
    expect(options.refetchOnWindowFocus).toBe(false);
    const client = new QueryClient();
    const data = await client.query(options);
    expect(data.bots).toHaveLength(7);
  });
});
