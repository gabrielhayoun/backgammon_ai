import fc from "fast-check";
import { describe, expect, it } from "vitest";

import {
  cubeArb,
  descriptionArb,
  diceArb,
  fixtureIdArb,
  positionArb,
} from "../../test/arbitraries/board";
import {
  BOARD_FIXTURE_FORMAT,
  BOARD_FIXTURE_VERSION,
  parseBoardFixtures,
} from "./board-fixtures";
import type { DiceState } from "./dice-and-cube";

function diceField(dice: DiceState): Readonly<Record<string, unknown>> {
  switch (dice.kind) {
    case "none":
      return {};
    case "rolled":
      return { dice: { roller: dice.roller, values: dice.values } };
  }
}

describe("parseBoardFixtures properties", () => {
  it("reads back any fixture written in format version 1", () => {
    fc.assert(
      fc.property(
        fixtureIdArb,
        descriptionArb,
        positionArb,
        diceArb,
        cubeArb,
        (id, description, position, dice, cube) => {
          const written = JSON.stringify({
            format: BOARD_FIXTURE_FORMAT,
            version: BOARD_FIXTURE_VERSION,
            fixtures: [
              {
                id,
                description,
                checkers: { white: position.white, black: position.black },
                ...diceField(dice),
                cube: { value: cube.value, owner: cube.owner },
              },
            ],
          });
          const decoded: unknown = JSON.parse(written);

          expect(parseBoardFixtures(decoded)).toEqual({
            ok: true,
            fixtures: [{ id, description, position, dice, cube }],
          });
        },
      ),
    );
  });
});
