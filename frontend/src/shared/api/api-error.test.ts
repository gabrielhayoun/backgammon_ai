import { describe, expect, it } from "vitest";
import { z } from "zod";

import { ApiError, describeApiError, toApiError } from "./api-error";

function zodError(): z.ZodError {
  const result = z.object({ id: z.string() }).safeParse({ id: 4 });
  if (result.success) {
    throw new Error("Expected the value to be refused.");
  }
  return result.error;
}

describe("toApiError", () => {
  it("reads the server's refusal from its error body", () => {
    const error = toApiError({ code: "FORBIDDEN", message: "not a participant" });

    expect(error).toBeInstanceOf(ApiError);
    expect(error.failure).toEqual({
      kind: "refused",
      code: "FORBIDDEN",
      message: "not a participant",
    });
    expect(error.message).toBe("FORBIDDEN: not a participant");
    expect(error.name).toBe("ApiError");
  });

  it.each([
    { name: "a ZodError from the response validator", error: zodError() },
    {
      name: "a RangeError from a mapper",
      error: new RangeError("state.game.board: odd"),
    },
  ])("calls $name an invalid response", ({ error }) => {
    expect(toApiError(error).failure.kind).toBe("invalid-response");
  });

  it.each([
    { name: "a failed fetch", error: new TypeError("Failed to fetch") },
    { name: "a proxy's text", error: "Error occurred while trying to proxy" },
    { name: "a body that is not an error response", error: { detail: "oops" } },
    { name: "nothing", error: undefined },
  ])("calls $name unreachable", ({ error }) => {
    expect(toApiError(error).failure).toEqual({ kind: "unreachable" });
  });

  it("keeps an ApiError as it is", () => {
    const error = new ApiError({ kind: "unreachable" });

    expect(toApiError(error)).toBe(error);
  });
});

describe("describeApiError", () => {
  it.each([
    {
      error: new ApiError({ kind: "refused", code: "NOT_FOUND", message: "m-1" }),
      text: "Not found: it may have been removed, or the server restarted.",
    },
    {
      error: new ApiError({ kind: "unreachable" }),
      text: "Can't reach the server. Check that it is running, then try again.",
    },
    {
      error: new ApiError({ kind: "invalid-response" }),
      text: "The server answered with something this page can't read. Reload the page.",
    },
  ])("says $text", ({ error, text }) => {
    expect(describeApiError(error)).toBe(text);
  });
});
