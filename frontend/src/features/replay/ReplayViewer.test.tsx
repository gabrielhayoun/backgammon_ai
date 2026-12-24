import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { toReplayPage } from "../../shared/match";
import { renderWithProviders } from "../../test/render-app";
import { FINISHED_REPLAY } from "../../test/replay-fixtures";
import { ReplayViewer } from "./ReplayViewer";

const REPLAY = toReplayPage(FINISHED_REPLAY, 0);
const ALICE = REPLAY.seats.white;

describe("ReplayViewer", () => {
  it("says so when a match has no events to replay", () => {
    renderWithProviders(
      <ReplayViewer
        replay={{ ...REPLAY, frames: [] }}
        me={ALICE}
        frame={null}
        onFrameChange={vi.fn()}
        links={{ history: () => null, room: () => null }}
      />,
    );

    expect(screen.getByText("This match has no events to replay.")).toBeVisible();
    expect(screen.queryByRole("slider")).toBeNull();
  });

  it("turns the board to the guest's seat: Black at the bottom for Black's guest", () => {
    renderWithProviders(
      <ReplayViewer
        replay={REPLAY}
        me={REPLAY.seats.black}
        frame={5}
        onFrameChange={vi.fn()}
        links={{ history: () => null, room: () => null }}
      />,
    );

    // Points are numbered from the viewer's side, so Black reads its own home board.
    expect(screen.getByRole("listitem", { name: "Black: Random" })).toHaveTextContent(
      "(you)",
    );
    expect(
      screen.getByRole("button", { name: "Point 6: 5 Black checkers" }),
    ).toBeVisible();
  });
});
