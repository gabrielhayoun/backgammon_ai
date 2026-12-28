import { describe, expect, it } from "vitest";

import {
  ClipArgumentError,
  defaultName,
  type ManifestEntry,
  parseClipArguments,
} from "./clip-args";

const MANIFEST: readonly ManifestEntry[] = [
  {
    id: "double-hit",
    record: "records/h2.jsonl.gz",
    game: 2,
    steps: "39-47",
    viewer: "black",
    hook: "Two on the bar",
    why: "The blunder.",
  },
  { id: "good-play", record: "records/s0.jsonl.gz", game: 0 },
];

describe("parseClipArguments", () => {
  it("makes the clip of a record, a game and a range of steps", () => {
    const options = parseClipArguments(
      [
        "--record",
        "r/x-001.jsonl.gz",
        "--game",
        "4",
        "--steps",
        "20-24",
        "--hook",
        "Wow",
      ],
      MANIFEST,
    );

    expect(options.requests).toEqual([
      {
        name: "x-001-g4-s20-24",
        record: "r/x-001.jsonl.gz",
        game: 4,
        steps: "20-24",
        hook: "Wow",
      },
    ]);
    expect(options.width).toBe(1080);
    expect(options.webm).toBe(true);
  });

  it("takes a name, a side and a lower resolution without the video", () => {
    const options = parseClipArguments(
      [
        "--record",
        "r.jsonl.gz",
        "--game",
        "0",
        "--name",
        "mine",
        "--viewer",
        "black",
      ].concat(["--width", "270", "--no-webm"]),
      MANIFEST,
    );

    expect(options.requests).toEqual([
      { name: "mine", record: "r.jsonl.gz", game: 0, viewer: "black" },
    ]);
    expect(options.width).toBe(270);
    expect(options.webm).toBe(false);
  });

  it("makes the candidates the manifest names, in the order asked", () => {
    const options = parseClipArguments(["--id", "good-play,double-hit"], MANIFEST);

    expect(options.requests.map((request) => request.name)).toEqual([
      "good-play",
      "double-hit",
    ]);
    expect(options.requests[1]).toEqual({
      name: "double-hit",
      record: "records/h2.jsonl.gz",
      game: 2,
      steps: "39-47",
      hook: "Two on the bar",
      viewer: "black",
    });
  });

  it("makes every candidate with --all", () => {
    expect(parseClipArguments(["--all"], MANIFEST).requests).toHaveLength(2);
  });

  it.each([
    [[], "name a clip"],
    [["--record", "r.jsonl.gz"], "name a clip"],
    [
      ["--id", "nope"],
      "no candidate clip named nope; the manifest has double-hit, good-play",
    ],
    [["--record", "r", "--game", "x"], "GAME is the game's index"],
    [["--record", "r", "--game=-1"], "GAME is the game's index"],
    [["--record", "r", "--game", "1", "--viewer", "grey"], "white or black"],
    [["--record", "r", "--game", "1", "--width", "12"], "--width"],
  ])("refuses %j: %s", (argv, message) => {
    expect(() => parseClipArguments(argv, MANIFEST)).toThrow(ClipArgumentError);
    expect(() => parseClipArguments(argv, MANIFEST)).toThrow(message);
  });
});

describe("defaultName", () => {
  it("names a clip by its record, game and steps", () => {
    expect(defaultName("a/b/claude-opus-5-5-vs-random-001.jsonl.gz", 0)).toBe(
      "claude-opus-5-5-vs-random-001-g0",
    );
    expect(defaultName("x.jsonl", 3, "7")).toBe("x-g3-s7");
  });
});
