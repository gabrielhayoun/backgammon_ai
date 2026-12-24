import { describe, expect, it } from "vitest";

import { asAudioContext, FakeAudioContext } from "../../test/fake-audio";
import { SoundBoard } from "./sound-board";

function setup(enabled = true) {
  const context = new FakeAudioContext();
  let created = 0;
  const board = new SoundBoard({
    createContext: () => {
      created += 1;
      return asAudioContext(context);
    },
    enabled: () => enabled,
  });
  return { board, context, created: () => created };
}

describe("SoundBoard", () => {
  it.each([
    { cue: "checker", started: ["oscillator", "noise"] },
    { cue: "hit", started: ["oscillator", "noise"] },
    { cue: "dice", started: ["noise", "noise", "noise", "noise"] },
  ] as const)("synthesises $cue", ({ cue, started }) => {
    const { board, context } = setup();

    board.play(cue);

    expect(context.started).toEqual(started);
    // Every sound starts now or later, and fades out to silence.
    for (const node of context.nodes.filter((each) => each.starts.length > 0)) {
      expect(node.starts[0]).toBeGreaterThanOrEqual(context.currentTime);
      expect(node.stops[0]).toBeGreaterThan(node.starts[0] ?? 0);
    }
    expect(
      context.nodes
        .filter((node) => node.kind === "gain")
        .every((gain) =>
          gain.gain.changes.some((change) => change.startsWith("ramp 0.0001")),
        ),
    ).toBe(true);
  });

  it("creates its context once, on first use", () => {
    const { board, created } = setup();

    expect(created()).toBe(0);
    board.play("checker");
    board.play("dice");

    expect(created()).toBe(1);
  });

  it("stays silent when sound is off", () => {
    const { board, context, created } = setup(false);

    board.play("hit");

    expect(context.nodes).toEqual([]);
    expect(created()).toBe(0);
  });

  it("resumes a suspended context, and when unlocked by a press", () => {
    const { board, context } = setup();
    context.state = "suspended";

    board.unlock();
    expect(context.resumed).toBe(1);
    context.state = "suspended";
    board.play("checker");

    expect(context.resumed).toBe(2);
  });

  it.each([
    { case: "without Web Audio", createContext: () => null },
    {
      case: "when the context cannot be created",
      createContext: () => {
        throw new DOMException("too many contexts", "NotSupportedError");
      },
    },
  ])("plays nothing $case", ({ createContext }) => {
    const board = new SoundBoard({ createContext, enabled: () => true });

    expect(() => {
      board.unlock();
      board.play("dice");
    }).not.toThrow();
  });
});
