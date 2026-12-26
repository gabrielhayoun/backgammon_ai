import { screen, within } from "@testing-library/react";
import { userEvent } from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";

import { toMatchId } from "../../shared/api";
import { type BotCatalogue, toBotCatalogue } from "../../shared/match";
import { axeViolations } from "../../test/axe";
import { claudeCatalogue } from "../../test/bot-catalogue";
import { guestSessionHandler, replayHandler, setupMockApi } from "../../test/mock-api";
import { renderWithProviders } from "../../test/render-app";
import {
  COMMENTED_REPLAY,
  FINISHED_REPLAY,
  type WireReplay,
} from "../../test/replay-fixtures";
import { type ReplayLinks, ReplayPage } from "./ReplayPage";

const LINKS: ReplayLinks = {
  history: (content) => <a href="/history">{content}</a>,
  room: (matchId, content) => <a href={`/matches/${matchId}`}>{content}</a>,
};
const BOTS = toBotCatalogue(claudeCatalogue());
const api = setupMockApi(guestSessionHandler());

interface HarnessProps {
  readonly initial: number | null;
  readonly bots: BotCatalogue | null;
  readonly matchId: string;
}

function Harness({ initial, bots, matchId }: HarnessProps) {
  const [frame, setFrame] = useState(initial);
  return (
    <main>
      <ReplayPage
        bots={bots}
        matchId={toMatchId(matchId)}
        frame={frame}
        onFrameChange={setFrame}
        links={LINKS}
      />
    </main>
  );
}

async function renderReplay(
  replay: WireReplay,
  {
    initial = null,
    bots = BOTS,
  }: { initial?: number | null; bots?: BotCatalogue | null } = {},
) {
  api.server.use(replayHandler(replay));
  const view = renderWithProviders(
    <Harness initial={initial} bots={bots} matchId={replay.match_id} />,
  );
  await screen.findByRole("slider", { name: "Event" });
  return view;
}

const commentary = () => screen.getByRole("region", { name: "Commentary" });
const events = () => within(screen.getByRole("list", { name: "Events" }));

describe("the replay's commentary (MSW frames of a match against Claude, BG-69)", () => {
  it("shows what Claude said with the event shown, and follows the scrubber and the keys", async () => {
    await renderReplay(COMMENTED_REPLAY, { initial: 6 });

    expect(
      within(commentary()).getByText("Splitting my back checkers to meet him."),
    ).toBeVisible();
    expect(within(commentary()).getByText("Claude Opus 5.5 (Black)")).toBeVisible();
    expect(within(commentary()).getByText("Comment")).toBeVisible();

    await userEvent.click(events().getByRole("button", { name: /^7\./ }));
    expect(within(commentary()).queryByText(/Splitting my back checkers/)).toBeNull();
    expect(
      within(commentary()).getByText("Nothing was said with this event."),
    ).toBeVisible();

    await userEvent.click(events().getByRole("button", { name: /^10\./ }));
    expect(
      within(commentary()).getByText(
        "Hitting loose is worth it: his bar point is made.",
      ),
    ).toBeVisible();
  });

  it("marks, in the list of events, the events that have commentary", async () => {
    await renderReplay(COMMENTED_REPLAY, { initial: 1 });

    const marked = events()
      .getAllByRole("button")
      .filter((button) => button.textContent.includes("with commentary"))
      .map((button) => button.textContent.split(".")[0]);

    expect(marked).toEqual(["6", "10"]);
    expect(
      events().getByRole("button", { name: /^6\..*, with commentary$/ }),
    ).toBeVisible();
    expect(events().getByRole("button", { name: /^5\./ })).not.toHaveAccessibleName(
      /commentary/,
    );
  });

  it("keeps the lines in a polite live region and the silence outside it", async () => {
    await renderReplay(COMMENTED_REPLAY, { initial: 6 });

    const lines = within(commentary()).getByRole("list", {
      name: "Said with this event",
    });
    expect(lines.parentElement).toHaveAttribute("aria-live", "polite");
    expect(
      within(commentary()).queryByText("Nothing was said with this event."),
    ).toBeNull();
  });

  it("shows the text as text, never as markup", async () => {
    const text = '<img src=x onerror="alert(1)"> **bold**';
    const frame = COMMENTED_REPLAY.frames[5];
    if (frame === undefined) {
      throw new Error("the commented replay has no frame 6");
    }
    const [line] = frame.commentary;
    if (line === undefined) {
      throw new Error("frame 6 has no commentary");
    }
    const frames = COMMENTED_REPLAY.frames.map((each) =>
      each.seq === 6 ? { ...each, commentary: [{ ...line, text }] } : each,
    );

    const view = await renderReplay({ ...COMMENTED_REPLAY, frames }, { initial: 6 });

    expect(within(commentary()).getByText(text)).toBeVisible();
    expect(view.container.querySelector("img")).toBeNull();
  });

  it("makes no claim about a bot while the catalogue is not loaded, and still shows its lines", async () => {
    await renderReplay(COMMENTED_REPLAY, { initial: 6, bots: null });

    expect(
      within(commentary()).getByText("Splitting my back checkers to meet him."),
    ).toBeVisible();
    expect(within(commentary()).queryByText(/does not comment/)).toBeNull();
  });

  it("is axe clean on a frame with commentary and on one without", async () => {
    const view = await renderReplay(COMMENTED_REPLAY, { initial: 6 });
    expect(await axeViolations(view.container)).toEqual([]);

    await userEvent.click(events().getByRole("button", { name: /^7\./ }));
    expect(await axeViolations(view.container)).toEqual([]);
  });
});

describe("the replay of a match against a bot that says nothing", () => {
  it("says that the bot does not comment, and does not pretend something was missed", async () => {
    await renderReplay(FINISHED_REPLAY, { initial: 5 });

    expect(
      within(commentary()).getByText("Random does not comment on its plays."),
    ).toBeVisible();
    expect(within(commentary()).queryByText(/Nothing was said/)).toBeNull();
    expect(
      events()
        .queryAllByRole("button")
        .some((button) => button.textContent.includes("commentary")),
    ).toBe(false);
  });
});

describe("the replay of a hot-seat match", () => {
  it("has no commentary section", async () => {
    const white = FINISHED_REPLAY.seats.white;
    await renderReplay(
      { ...FINISHED_REPLAY, seats: { white, black: white } },
      { initial: 5 },
    );

    expect(screen.queryByRole("region", { name: "Commentary" })).toBeNull();
  });
});
