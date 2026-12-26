import { describe, expect, it } from "vitest";

import { line } from "../../test/commentary";
import { toUserId } from "../api";
import type { CommentarySpeaker, Seats } from "../match";
import {
  announcementText,
  authorText,
  emptyText,
  KIND_NAMES,
  noticeText,
  silentNote,
} from "./commentary-text";

const SEATS: Seats = {
  white: { id: toUserId("u-alice"), displayName: "Alice", kind: "guest" },
  black: {
    id: toUserId("bot-claude-opus-5-5"),
    displayName: "Claude Opus 5.5",
    kind: "bot",
  },
};

const speaker = (
  side: CommentarySpeaker["side"],
  name: string,
  talk: CommentarySpeaker["talk"],
): CommentarySpeaker => ({ side, name, talk });

describe("the words of the panel", () => {
  it("names the kinds of line", () => {
    expect(KIND_NAMES).toEqual({
      comment: "Comment",
      analysis: "Analysis",
      notice: "Notice",
    });
  });

  it("names an author by the bot at the seat and the seat's colour", () => {
    expect(authorText(SEATS, "black")).toBe("Claude Opus 5.5 (Black)");
  });

  it("says that a silent bot does not comment, for one bot or two", () => {
    expect(silentNote([speaker("black", "Random", "none")])).toBe(
      "Random does not comment on its plays.",
    );
    expect(
      silentNote([
        speaker("white", "Random", "none"),
        speaker("black", "Heuristic", "none"),
      ]),
    ).toBe("Random and Heuristic do not comment on their plays.");
  });

  it("names a bot once when it holds both seats", () => {
    expect(
      silentNote([
        speaker("white", "Random", "none"),
        speaker("black", "Random", "none"),
      ]),
    ).toBe("Random does not comment on its plays.");
  });

  it("says nothing about bots that talk, or that the catalogue does not list", () => {
    expect(silentNote([speaker("black", "Claude", "comment")])).toBeNull();
    expect(silentNote([speaker("black", "Claude", "unknown")])).toBeNull();
    expect(silentNote([])).toBeNull();
  });

  it("says nothing has been said, and what to expect from the bots that talk", () => {
    expect(emptyText([speaker("black", "Claude Opus 5.5", "comment")])).toBe(
      "Nothing has been said yet. Claude Opus 5.5 comments after each play.",
    );
    expect(emptyText([speaker("black", "TD 2-ply", "analysis")])).toBe(
      "Nothing has been said yet. TD 2-ply says its chances after each play.",
    );
    expect(
      emptyText([
        speaker("white", "Claude", "comment"),
        speaker("black", "TD 0-ply", "analysis"),
      ]),
    ).toBe(
      "Nothing has been said yet. Claude comments after each play. TD 0-ply says its chances after each play.",
    );
  });

  it("claims nothing about a bot it does not know", () => {
    expect(emptyText([speaker("black", "Mystery", "unknown")])).toBe(
      "Nothing has been said yet.",
    );
  });

  it("leaves the silent note to say it all when every bot is silent", () => {
    expect(emptyText([speaker("black", "Random", "none")])).toBeNull();
  });

  it("still says nothing has been said when one bot is silent and the other talks", () => {
    expect(
      emptyText([
        speaker("white", "Random", "none"),
        speaker("black", "Claude", "comment"),
      ]),
    ).toBe("Nothing has been said yet. Claude comments after each play.");
  });

  it("puts a notice's seat before the server's words", () => {
    expect(noticeText(line(4, { kind: "notice", text: "Claude is resting." }))).toBe(
      "Black: Claude is resting.",
    );
  });
});

describe("announcementText", () => {
  it("says one line with its author and kind", () => {
    expect(announcementText([line(4, { text: "Hitting loose." })], SEATS)).toBe(
      "Claude Opus 5.5, comment: Hitting loose.",
    );
  });

  it("sums several lines up: their count and the latest", () => {
    const lines = [line(2), line(4), line(6, { kind: "analysis", text: "wins 51%" })];

    expect(announcementText(lines, SEATS)).toBe(
      "3 new lines. Latest, Claude Opus 5.5, analysis: wins 51%",
    );
  });

  it("says nothing for no lines", () => {
    expect(announcementText([], SEATS)).toBe("");
  });
});
