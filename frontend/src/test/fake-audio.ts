/**
 * An in-memory `AudioContext` for the sound board's tests (Z303): it records the nodes
 * created and the sounds started, so a test reads what would be heard. Only what the
 * sound board uses is implemented.
 */

class FakeParam {
  readonly changes: string[] = [];

  setValueAtTime(value: number, at: number): this {
    this.changes.push(`set ${String(value)} at ${String(at)}`);
    return this;
  }

  exponentialRampToValueAtTime(value: number, at: number): this {
    this.changes.push(`ramp ${String(value)} at ${String(at)}`);
    return this;
  }
}

class FakeNode {
  readonly kind: string;
  readonly outputs: FakeNode[] = [];
  readonly starts: number[] = [];
  readonly stops: number[] = [];
  readonly frequency = new FakeParam();
  readonly gain = new FakeParam();
  type = "";
  buffer: unknown = null;

  constructor(kind: string) {
    this.kind = kind;
  }

  connect<T extends FakeNode>(destination: T): T {
    this.outputs.push(destination);
    return destination;
  }

  start(at = 0): void {
    this.starts.push(at);
  }

  stop(at = 0): void {
    this.stops.push(at);
  }
}

/** The fake context, with what was created on it. */
export class FakeAudioContext {
  state: "suspended" | "running" = "running";
  currentTime = 10;
  readonly sampleRate = 8000;
  readonly destination = new FakeNode("destination");
  readonly nodes: FakeNode[] = [];
  resumed = 0;

  resume(): Promise<void> {
    this.resumed += 1;
    this.state = "running";
    return Promise.resolve();
  }

  createOscillator(): FakeNode {
    return this.#node("oscillator");
  }

  createGain(): FakeNode {
    return this.#node("gain");
  }

  createBiquadFilter(): FakeNode {
    return this.#node("filter");
  }

  createBufferSource(): FakeNode {
    return this.#node("noise");
  }

  createBuffer(_channels: number, length: number) {
    const data = new Float32Array(length);
    return { getChannelData: () => data };
  }

  /** The sources started, by kind, in order: `oscillator` or `noise`. */
  get started(): readonly string[] {
    return this.nodes.filter((node) => node.starts.length > 0).map((node) => node.kind);
  }

  #node(kind: string): FakeNode {
    const node = new FakeNode(kind);
    this.nodes.push(node);
    return node;
  }
}

/**
 * The fake as the browser's type, for the sound board's `createContext`.
 *
 * @param context - The fake.
 * @returns The same object, typed as an `AudioContext`.
 */
export function asAudioContext(context: FakeAudioContext): AudioContext {
  return context as unknown as AudioContext;
}
