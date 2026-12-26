import { describe, expect, it } from "vitest";

import { claudeCatalogue, ladderCatalogue } from "../../test/bot-catalogue";
import { CLAUDE, line, TD_TWO_PLY } from "../../test/commentary";
import { GUEST_ALICE } from "../../test/protocol-frames";
import { toBotCatalogue } from "./bot-mapping";
import { linesAt, mergeCommentary, noticesOf, speakersOf } from "./commentary";
import { toUser } from "./match-mapping";
import type { Seats } from "./match-types";

const ALICE = toUser(GUEST_ALICE);
const OPUS = toUser(CLAUDE);
const TD = toUser(TD_TWO_PLY);
const RANDOM = toUser({ id: "bot-random", display_name: "Random", kind: "bot" });

describe("mergeCommentary", () => {
  it("keeps the lines in seq order, and in arrival order within a seq", () => {
    const first = line(4, { text: "first" });
    const second = line(4, { kind: "analysis", text: "second" });

    const merged = mergeCommentary(mergeCommentary([], [line(6), first]), [
      second,
      line(2),
    ]);

    expect(merged.map((each) => each.seq)).toEqual([2, 4, 4, 6]);
    expect(merged.filter((each) => each.seq === 4)).toEqual([first, second]);
  });

  it("keeps a line once for each seq, author and kind", () => {
    const held = [line(4), line(6)];

    const merged = mergeCommentary(held, [line(6), line(8), line(8)]);

    expect(merged.map((each) => each.seq)).toEqual([4, 6, 8]);
  });

  it("tells a comment, an analysis and a notice of one event apart", () => {
    const lines = [line(4), line(4, { kind: "analysis" }), line(4, { kind: "notice" })];

    expect(mergeCommentary([], lines)).toHaveLength(3);
  });

  it("tells two authors apart at one seq", () => {
    const other = line(4, { author: TD.id, side: "white" });

    expect(mergeCommentary([line(4)], [other])).toHaveLength(2);
  });

  it("returns the list it was given when nothing is new, so that a store does not change", () => {
    const held = [line(4), line(6)];

    expect(mergeCommentary(held, [])).toBe(held);
    expect(mergeCommentary(held, [line(4)])).toBe(held);
  });

  it("does not change the lists it is given", () => {
    const held = [line(6)];

    mergeCommentary(held, [line(2)]);

    expect(held).toEqual([line(6)]);
  });
});

describe("speakersOf", () => {
  const bots = toBotCatalogue(claudeCatalogue());

  it("says how each bot at a seat talks, from the catalogue", () => {
    const seats: Seats = {
      white: OPUS,
      black: toUser({ ...TD_TWO_PLY, id: "bot-td-0ply", display_name: "TD 0-ply" }),
    };

    expect(speakersOf(seats, bots)).toEqual([
      { side: "white", name: "Claude Opus 5.5", talk: "comment" },
      { side: "black", name: "TD 0-ply", talk: "analysis" },
    ]);
  });

  it("lists a person's opponent only, and says a silent bot says nothing", () => {
    expect(speakersOf({ white: ALICE, black: RANDOM }, bots)).toEqual([
      { side: "black", name: "Random", talk: "none" },
    ]);
  });

  it("makes no claim about a bot the catalogue does not list, or while it is not loaded", () => {
    const unlisted = toBotCatalogue(ladderCatalogue());

    expect(speakersOf({ white: ALICE, black: OPUS }, unlisted)).toEqual([
      { side: "black", name: "Claude Opus 5.5", talk: "unknown" },
    ]);
    expect(speakersOf({ white: ALICE, black: OPUS }, null)).toEqual([
      { side: "black", name: "Claude Opus 5.5", talk: "unknown" },
    ]);
  });

  it("lists nobody in hot-seat, where one guest holds both seats", () => {
    expect(speakersOf({ white: ALICE, black: ALICE }, bots)).toEqual([]);
  });

  it("lists both seats of one bot that holds both", () => {
    expect(
      speakersOf({ white: RANDOM, black: RANDOM }, bots).map((s) => s.side),
    ).toEqual(["white", "black"]);
  });
});

describe("noticesOf", () => {
  it("gives the latest notice of each seat, White first", () => {
    const lines = [
      line(2, { kind: "notice", side: "black", text: "old" }),
      line(3, { kind: "comment" }),
      line(5, { kind: "notice", side: "white", text: "white's" }),
      line(8, { kind: "notice", side: "black", text: "new" }),
    ];

    expect(noticesOf(lines).map((notice) => notice.text)).toEqual(["white's", "new"]);
  });

  it("gives nothing when no seat fell back", () => {
    expect(noticesOf([line(2), line(4, { kind: "analysis" })])).toEqual([]);
  });
});

describe("linesAt", () => {
  it("gives the lines said with one event", () => {
    const lines = [line(2), line(4), line(4, { kind: "analysis" }), line(6)];

    expect(linesAt(lines, 4).map((each) => each.kind)).toEqual(["comment", "analysis"]);
    expect(linesAt(lines, 5)).toEqual([]);
  });
});
