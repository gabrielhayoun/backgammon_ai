import { useQuery } from "@tanstack/react-query";

import { Board, OPENING_VIEW } from "../../shared/board";
import { HeroControls } from "./HeroControls";
import { HeroFrame } from "./HeroFrame";
import { type HeroFeel, HeroPlayer } from "./HeroPlayer";
import { describeHero } from "./landing-text";
import { type LoadRecording, recordingQueryOptions } from "./load-recording";

/** Props of {@link HeroFigure}. */
export interface HeroFigureProps {
  readonly feel: HeroFeel;
  /** Where the recording comes from: its own chunk in the app, a fake in tests. */
  readonly load: LoadRecording;
}

/**
 * The hero (BG-76): the board at its opening set-up at once, so that the page has its
 * shape at the first paint, and the recorded match's player in its place as soon as the
 * recording has loaded, which starts after that paint (the query runs in an effect). It
 * calls no server: with the API down the hero plays all the same, and a recording that
 * cannot be read leaves the opening board, says so, and breaks nothing else.
 */
export function HeroFigure({ feel, load }: HeroFigureProps) {
  const recording = useQuery(recordingQueryOptions(load));
  if (recording.data !== undefined) {
    return <HeroPlayer replay={recording.data} feel={feel} />;
  }
  return (
    <HeroFrame
      caption={describeHero(null, recording.isError)}
      board={<Board view={OPENING_VIEW} viewer="white" label="Recorded game" />}
      controls={<HeroControls playing={false} disabled onToggle={noop} />}
    />
  );
}

function noop(): void {
  // The control is disabled until there is something to play.
}
