import type { SoundCue, SoundPlayer } from "./sound-cue";

/** What a {@link SoundBoard} needs. */
export interface SoundBoardOptions {
  /** Creates the page's audio context; `null` where Web Audio is missing. */
  readonly createContext: () => AudioContext | null;
  /** Whether sound effects play now (the player's setting). */
  readonly enabled: () => boolean;
}

/** The quietest gain an exponential ramp can reach: silence, to the ear. */
const SILENT = 0.0001;
/** Seconds of white noise, enough for the longest burst. */
const NOISE_SECONDS = 0.2;

interface Tone {
  readonly from: number;
  readonly to: number;
  readonly seconds: number;
  readonly volume: number;
  readonly wave: OscillatorType;
}

interface Burst {
  readonly after: number;
  readonly seconds: number;
  readonly volume: number;
  /** The centre of the band of noise kept, in hertz. */
  readonly band: number;
}

/** Each cue as tones and bursts of noise: synthesised, so no audio file ships. */
const SOUNDS: Readonly<
  Record<
    SoundCue,
    { readonly tones: readonly Tone[]; readonly bursts: readonly Burst[] }
  >
> = Object.freeze({
  // A checker landing: a short falling knock and a click.
  checker: {
    tones: [{ from: 700, to: 220, seconds: 0.07, volume: 0.3, wave: "triangle" }],
    bursts: [{ after: 0, seconds: 0.03, volume: 0.15, band: 2500 }],
  },
  // A hit: a lower, longer thud.
  hit: {
    tones: [{ from: 300, to: 90, seconds: 0.16, volume: 0.45, wave: "sine" }],
    bursts: [{ after: 0, seconds: 0.08, volume: 0.3, band: 900 }],
  },
  // Dice: four clicks of rattling.
  dice: {
    tones: [],
    bursts: [
      { after: 0, seconds: 0.03, volume: 0.25, band: 3200 },
      { after: 0.06, seconds: 0.03, volume: 0.2, band: 2600 },
      { after: 0.13, seconds: 0.03, volume: 0.25, band: 3600 },
      { after: 0.19, seconds: 0.04, volume: 0.2, band: 2900 },
    ],
  },
});

/**
 * The game's sound effects (BG-28), synthesised with the Web Audio API: features call
 * {@link play} and never touch Web Audio. The context is created on first use; browsers
 * start it suspended until the page is used, so {@link unlock} resumes it from the room's
 * first press. Where Web Audio is missing or refuses a context, it is silent.
 */
export class SoundBoard implements SoundPlayer {
  readonly #options: SoundBoardOptions;
  /** `undefined` until first use; `null` when no context can be had. */
  #context: AudioContext | null | undefined = undefined;
  #noise: AudioBuffer | null = null;

  constructor(options: SoundBoardOptions) {
    this.#options = options;
  }

  /** Creates and resumes the audio context; call it from a press or a key. */
  unlock(): void {
    const context = this.#contextOf();
    if (context !== null) {
      this.#resume(context);
    }
  }

  /**
   * Plays a cue now, when sound is on.
   *
   * @param cue - The sound.
   */
  play(cue: SoundCue): void {
    if (!this.#options.enabled()) {
      return;
    }
    const context = this.#contextOf();
    if (context === null) {
      return;
    }
    this.#resume(context);
    const now = context.currentTime;
    const { tones, bursts } = SOUNDS[cue];
    for (const tone of tones) {
      this.#tone(context, now, tone);
    }
    for (const burst of bursts) {
      this.#burst(context, now + burst.after, burst);
    }
  }

  #contextOf(): AudioContext | null {
    if (this.#context === undefined) {
      try {
        this.#context = this.#options.createContext();
      } catch {
        this.#context = null;
      }
    }
    return this.#context;
  }

  #resume(context: AudioContext): void {
    if (context.state === "suspended") {
      context.resume().catch(() => undefined);
    }
  }

  #envelope(
    context: AudioContext,
    at: number,
    seconds: number,
    volume: number,
  ): GainNode {
    const gain = context.createGain();
    gain.gain.setValueAtTime(volume, at);
    gain.gain.exponentialRampToValueAtTime(SILENT, at + seconds);
    gain.connect(context.destination);
    return gain;
  }

  #tone(context: AudioContext, at: number, tone: Tone): void {
    const oscillator = context.createOscillator();
    oscillator.type = tone.wave;
    oscillator.frequency.setValueAtTime(tone.from, at);
    oscillator.frequency.exponentialRampToValueAtTime(tone.to, at + tone.seconds);
    oscillator.connect(this.#envelope(context, at, tone.seconds, tone.volume));
    oscillator.start(at);
    oscillator.stop(at + tone.seconds);
  }

  #burst(context: AudioContext, at: number, burst: Burst): void {
    const source = context.createBufferSource();
    source.buffer = this.#noiseOf(context);
    const filter = context.createBiquadFilter();
    filter.type = "bandpass";
    filter.frequency.setValueAtTime(burst.band, at);
    source
      .connect(filter)
      .connect(this.#envelope(context, at, burst.seconds, burst.volume));
    source.start(at);
    source.stop(at + burst.seconds);
  }

  #noiseOf(context: AudioContext): AudioBuffer {
    if (this.#noise === null) {
      const length = Math.ceil(context.sampleRate * NOISE_SECONDS);
      const noise = context.createBuffer(1, length, context.sampleRate);
      const samples = noise.getChannelData(0);
      for (let index = 0; index < length; index += 1) {
        samples[index] = Math.random() * 2 - 1;
      }
      this.#noise = noise;
    }
    return this.#noise;
  }
}
