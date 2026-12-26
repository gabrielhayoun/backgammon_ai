import { describe, expect, it } from "vitest";

import { FINISHED_REPLAY } from "../../test/replay-fixtures";
import { WireMappingError } from "../match/match-mapping";
import { readReplay } from "./recorded-replay";

function failure(json: unknown): WireMappingError {
  try {
    readReplay(json);
  } catch (error) {
    if (error instanceof WireMappingError) {
      return error;
    }
    throw error;
  }
  throw new Error("The replay was read.");
}

describe("readReplay", () => {
  it("reads a finished replay of one page into domain values", () => {
    const replay = readReplay({ ...FINISHED_REPLAY, next_after: null });

    expect(replay.frames).toHaveLength(FINISHED_REPLAY.frames.length);
    expect(replay.frames[0]?.event.type).toBe("match_created");
    expect(replay.version).toBe(FINISHED_REPLAY.frames.length);
    expect(replay.status).toBe("finished");
    expect(replay.seats.white.displayName).toBe(
      FINISHED_REPLAY.seats.white.display_name,
    );
  });

  it("names the fields a value gets wrong", () => {
    const error = failure({ ...FINISHED_REPLAY, status: "paused" });

    expect(error.path).toBe("replay");
    expect(error.detail).toContain("status");
  });

  it("refuses a replay that is not the whole match", () => {
    expect(failure({ ...FINISHED_REPLAY, next_after: 5 }).path).toBe("next_after");
  });

  it("refuses frames that do not number from 1", () => {
    const [, ...rest] = FINISHED_REPLAY.frames;

    expect(failure({ ...FINISHED_REPLAY, frames: rest, next_after: null }).path).toBe(
      "frames[0].seq",
    );
  });

  it("refuses a replay with fewer frames than its version", () => {
    const frames = FINISHED_REPLAY.frames.slice(0, 5);

    expect(
      failure({ ...FINISHED_REPLAY, frames, next_after: null, version: 9 }).path,
    ).toBe("version");
  });

  it("refuses a value that is not a replay", () => {
    expect(failure(null).path).toBe("replay");
  });
});
