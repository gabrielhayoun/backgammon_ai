/**
 * Sound effects (BG-28): `SoundBoard`, which synthesises the dice, checker and hit
 * sounds with the Web Audio API, and the `SoundPlayer` port the animations call.
 *
 * @packageDocumentation
 */

export type { SoundBoardOptions } from "./sound-board";
export { SoundBoard } from "./sound-board";
export type { SoundCue, SoundPlayer } from "./sound-cue";
export { useAudioUnlock } from "./use-audio-unlock";
