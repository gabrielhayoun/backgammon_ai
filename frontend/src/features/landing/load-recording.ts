import { queryOptions } from "@tanstack/react-query";

import { readReplay } from "../../shared/api";
import type { Replay } from "../../shared/match";

/** Loads the recorded match. */
export type LoadRecording = () => Promise<Replay>;

/**
 * Loads the recorded match from its own chunk: the dynamic `import()` is not requested
 * until the hero asks for it, after the first paint (BG-76, TY733), and the file is read
 * as any replay is, through the generated schema (TY405).
 *
 * @returns The recording.
 */
export async function loadRecording(): Promise<Replay> {
  const recorded = await import("./landing-match.json");
  return readReplay(recorded.default);
}

/** The key of the recording in the query cache. */
export const RECORDING_KEY = ["landing", "recording"] as const;

/**
 * The Query options of the recording: read once per visit, never refetched, never
 * retried (a file that does not parse will not parse the next time).
 *
 * @param load - Where the recording comes from.
 * @returns Options for `useQuery`.
 */
export function recordingQueryOptions(load: LoadRecording) {
  return queryOptions({
    queryKey: RECORDING_KEY,
    queryFn: load,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
    structuralSharing: false,
  });
}
