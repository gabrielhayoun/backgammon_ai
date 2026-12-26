import { describe, expect, it } from "vitest";

import { readReplay } from "../../shared/api";
import { zMatchReplay } from "../../shared/api/generated/zod.gen";
import recorded from "./landing-match.json";
import { loadRecording } from "./load-recording";

// The recording is written by backend/server/scripts/record_landing_match.py: these tests
// check that it is what the page needs, in the replay endpoint's format.

describe("the recorded match", () => {
  it("is a MatchReplay of the generated contract", () => {
    expect(zMatchReplay.safeParse(recorded).success).toBe(true);
  });

  it("is a finished match between two bots, with every frame numbered", () => {
    const replay = readReplay(recorded);

    expect(replay.status).toBe("finished");
    expect(replay.frames[0]?.event.type).toBe("match_created");
    expect(replay.frames.at(-1)?.event.type).toBe("match_won");
    expect(replay.frames.at(-1)?.state.winner).not.toBeNull();
    expect(replay.seats.white.kind).toBe("bot");
    expect(replay.seats.black.kind).toBe("bot");
    expect(replay.frames.map((frame) => frame.seq)).toEqual(
      replay.frames.map((_, index) => index + 1),
    );
  });

  it("carries no analysis, which the hero does not draw", () => {
    expect(readReplay(recorded).frames.every((frame) => frame.analysis === null)).toBe(
      true,
    );
  });

  it("is small enough for the page's budget: 64 KiB, which gzips to a few", () => {
    // The file is ASCII, so the characters of its compact form are its bytes.
    expect(JSON.stringify(recorded).length).toBeLessThanOrEqual(64 * 1024);
  });

  it("is what the page's loader reads", async () => {
    expect(await loadRecording()).toEqual(readReplay(recorded));
  });
});
