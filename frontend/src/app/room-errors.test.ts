import { describe, expect, it } from "vitest";

import { ApiError } from "../shared/api";
import {
  describeRoomError,
  describeWatchError,
  InvalidMatchIdError,
  parseMatchIdParam,
} from "./room-errors";

describe("parseMatchIdParam", () => {
  it("brands an identifier of the contract", () => {
    expect(parseMatchIdParam("m-42")).toBe("m-42");
  });

  it.each(["has space", "", "x".repeat(65), "slash/inside"])("refuses %j", (value) => {
    expect(() => parseMatchIdParam(value)).toThrow(InvalidMatchIdError);
  });
});

describe("describeRoomError", () => {
  const wrapped = new Error("params failed", {
    cause: new InvalidMatchIdError("has space"),
  });

  it.each([
    {
      name: "an invalid id",
      error: new InvalidMatchIdError("has space"),
      text: { title: "No such match", retry: false },
    },
    {
      name: "an invalid id, as the router wraps it",
      error: wrapped,
      text: { title: "No such match", text: "This address does not name a match." },
    },
    {
      name: "an unknown match",
      error: new ApiError({ kind: "refused", code: "NOT_FOUND", message: "m-42" }),
      text: { title: "No such match", retry: false },
    },
    {
      name: "another's match",
      error: new ApiError({ kind: "refused", code: "FORBIDDEN", message: "m-42" }),
      text: { title: "Not your match", retry: false },
    },
    {
      name: "a session that cannot be renewed",
      error: new ApiError({
        kind: "refused",
        code: "NOT_AUTHENTICATED",
        message: "no session",
      }),
      text: {
        title: "The match could not be loaded",
        text: "Your session has expired.",
        retry: true,
      },
    },
    {
      name: "an unreachable server",
      error: new ApiError({ kind: "unreachable" }),
      text: { title: "The match could not be loaded", retry: true },
    },
    {
      name: "anything else",
      error: new TypeError("boom"),
      text: { title: "Something went wrong", retry: true },
    },
  ])("explains $name", ({ error, text }) => {
    expect(describeRoomError(error)).toMatchObject(text);
  });
});

describe("describeWatchError", () => {
  it("says plainly that a match that is not an exhibition cannot be watched", () => {
    const error = new ApiError({ kind: "refused", code: "FORBIDDEN", message: "m-42" });

    expect(describeWatchError(error)).toEqual({
      title: "This match cannot be watched",
      text: "Only matches between two bots, started from the arena, can be watched. A game that someone plays is private to its players.",
      retry: false,
    });
  });

  it.each<{ readonly name: string; readonly error: unknown }>([
    {
      name: "an unknown match",
      error: new ApiError({ kind: "refused", code: "NOT_FOUND", message: "m-42" }),
    },
    { name: "an unreachable server", error: new ApiError({ kind: "unreachable" }) },
    { name: "an invalid id", error: new InvalidMatchIdError("has space") },
    { name: "anything else", error: new TypeError("boom") },
  ])("explains $name as the game room does", ({ error }) => {
    expect(describeWatchError(error)).toEqual(describeRoomError(error));
  });
});
