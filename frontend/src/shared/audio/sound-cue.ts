/** A sound effect of the game (BG-28): dice rolling, a checker landing, a hit. */
export type SoundCue = "dice" | "checker" | "hit";

/** Plays sound effects; the services that animate the game call it, never Web Audio. */
export interface SoundPlayer {
  play(cue: SoundCue): void;
}
