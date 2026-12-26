import { describe, expect, it } from "vitest";

import { exhibition, exhibitions, finishedExhibition } from "../../test/arena-fixtures";
import { toExhibition, toExhibitions } from "./arena-mapping";
import { WireMappingError } from "./match-mapping";

describe("toExhibition", () => {
  it("maps a match in progress: names, levels, format, score and the paid flag", () => {
    expect(toExhibition(exhibition())).toEqual({
      matchId: "m-01a2a7ee",
      seats: {
        white: {
          id: "bot-claude-opus-5-5",
          displayName: "Claude Opus 5.5",
          kind: "bot",
        },
        black: { id: "bot-td-1ply", displayName: "TD 1-ply", kind: "bot" },
      },
      difficulties: { white: "hard", black: null },
      format: { length: 3, jacoby: false },
      score: { white: 1, black: 0 },
      status: "in_progress",
      winner: null,
      paid: true,
      startedAt: "2026-12-25T18:00:00Z",
      finishedAt: null,
    });
  });

  it("maps a finished match with its winner and its end", () => {
    expect(toExhibition(finishedExhibition())).toMatchObject({
      status: "finished",
      winner: "black",
      finishedAt: "2026-12-25T18:07:00Z",
      paid: false,
    });
  });

  it("maps a money game's Jacoby rule", () => {
    expect(
      toExhibition(exhibition({ format: { type: "money", jacoby: true } })).format,
    ).toEqual({ length: null, jacoby: true });
  });

  it.each([
    {
      what: "a match in progress with a winner",
      wire: () => exhibition({ winner: "white" }),
      path: "winner",
    },
    {
      what: "a finished match without a winner",
      wire: () => finishedExhibition({ winner: null }),
      path: "winner",
    },
    {
      what: "a match in progress with an end time",
      wire: () => exhibition({ finished_at: "2026-12-25T19:00:00Z" }),
      path: "finished_at",
    },
    {
      what: "a finished match without an end time",
      wire: () => finishedExhibition({ finished_at: null }),
      path: "finished_at",
    },
  ])("refuses $what", ({ wire, path }) => {
    expect(() => toExhibition(wire())).toThrow(
      expect.objectContaining({ name: "WireMappingError", path }) as Error,
    );
  });
});

describe("toExhibitions", () => {
  it("keeps the server's order", () => {
    const list = toExhibitions(exhibitions(exhibition(), finishedExhibition()));

    expect(list.map((entry) => entry.status)).toEqual(["in_progress", "finished"]);
  });

  it("is empty when nothing ran", () => {
    expect(toExhibitions(exhibitions())).toEqual([]);
  });

  it("names the faulty line in the list", () => {
    const wire = exhibitions(exhibition(), exhibition({ winner: "black" }));

    expect(() => toExhibitions(wire)).toThrow(WireMappingError);
    expect(() => toExhibitions(wire)).toThrow(/matches\.1\.winner/);
  });

  it("lets an error of another kind through: an id that cannot be a match's", () => {
    const wire = exhibitions(exhibition({ match_id: "has space" }));

    expect(() => toExhibitions(wire)).toThrow(RangeError);
    expect(() => toExhibitions(wire)).not.toThrow(WireMappingError);
  });
});
