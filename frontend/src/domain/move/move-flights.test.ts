import { describe, expect, it } from "vitest";

import { BoardGeometry } from "../board";
import { playGraph } from "../../test/play-graphs";
import { checkerFlights } from "./move-flights";

const WHITE_VIEW = new BoardGeometry(1, { viewer: "white", homeSide: "right" });
const BLACK_VIEW = new BoardGeometry(1, { viewer: "black", homeSide: "left" });

describe("checkerFlights", () => {
  it("flies the top checker of the source to the top of the destination", () => {
    const { position } = playGraph("opening-6-1");

    const [flight, ...others] = checkerFlights(WHITE_VIEW, position, "white", {
      from: 13,
      to: 7,
      hit: false,
    });

    expect(others).toEqual([]);
    expect(flight).toEqual({
      id: "white-7-0",
      kind: "hop",
      from: WHITE_VIEW.checkerCenter(WHITE_VIEW.placeOf("white", 13), 4, 5),
      to: WHITE_VIEW.checkerCenter(WHITE_VIEW.placeOf("white", 7), 0, 1),
    });
  });

  it("flies a hit checker to its bar, in any orientation", () => {
    const { position } = playGraph("hit-or-not");

    const flights = checkerFlights(BLACK_VIEW, position, "white", {
      from: 13,
      to: 9,
      hit: true,
    });

    expect(flights.map((flight) => [flight.id, flight.kind])).toEqual([
      ["white-9-0", "hop"],
      ["black-25-0", "hit"],
    ]);
    // White's 9 point is Black's 16 point; the hit checker leaves it for Black's bar.
    expect(flights[1]?.from).toEqual(
      BLACK_VIEW.checkerCenter(BLACK_VIEW.placeOf("black", 16), 0, 1),
    );
    expect(flights[1]?.to).toEqual(
      BLACK_VIEW.checkerCenter(BLACK_VIEW.placeOf("black", 25), 0, 1),
    );
  });

  it("bears a checker off into its tray", () => {
    const { position } = playGraph("last-checker-one-or-two-dice");

    const [flight] = checkerFlights(WHITE_VIEW, position, "white", {
      from: 5,
      to: 0,
      hit: false,
    });

    expect(flight?.id).toBe("white-0-14");
  });

  it("flies nothing when no checker is there to move", () => {
    const { position } = playGraph("opening-6-1");

    expect(
      checkerFlights(WHITE_VIEW, position, "white", { from: 12, to: 7, hit: false }),
    ).toEqual([]);
  });
});
