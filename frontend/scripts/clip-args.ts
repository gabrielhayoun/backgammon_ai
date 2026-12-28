// The arguments of `make clip` and `make clips` (BG-89, `scripts/clip.ts`): which clips to
// make, from the command line or from the manifest of candidate clips. Nothing here starts a
// process or touches a file, so it is tested on its own (`clip-args.test.ts`).

import { basename } from "node:path";
import { parseArgs } from "node:util";

/** A clip to make: a game of a record, or a stretch of one. */
export interface ClipRequest {
  /** The clip's name: its folder under `frontend/clips/` and its files'. */
  readonly name: string;
  /** The record file (`.jsonl.gz`), from the repository's root. */
  readonly record: string;
  /** The game's index in the record. */
  readonly game: number;
  /** The steps to show, as `20-24`; the whole game when left out. */
  readonly steps?: string;
  /** The title card's line: why to watch. */
  readonly hook?: string;
  /** The side at the bottom of the board; the side the models talk for when left out. */
  readonly viewer?: "white" | "black";
}

/** What the manifest of candidate clips holds for one clip. */
export interface ManifestEntry extends Omit<ClipRequest, "name"> {
  /** The clip's name. */
  readonly id: string;
  /** Why it is worth watching, for the page that lists the candidates. */
  readonly why?: string;
}

/** What to do. */
export interface ClipOptions {
  readonly requests: readonly ClipRequest[];
  /** The clip's width in pixels; the height is 16/9 of it. */
  readonly width: number;
  /** Whether to record the WebM (it takes as long as the clip lasts). */
  readonly webm: boolean;
}

/** A usage error: the message says what to change. */
export class ClipArgumentError extends Error {}

/** The width of a real clip. */
export const FULL_WIDTH = 1080;

function side(text: string): "white" | "black" {
  if (text !== "white" && text !== "black") {
    throw new ClipArgumentError(`--viewer is white or black, not ${text}`);
  }
  return text;
}

function fromManifest(entry: ManifestEntry): ClipRequest {
  return {
    name: entry.id,
    record: entry.record,
    game: entry.game,
    ...(entry.steps === undefined ? {} : { steps: entry.steps }),
    ...(entry.hook === undefined ? {} : { hook: entry.hook }),
    ...(entry.viewer === undefined ? {} : { viewer: entry.viewer }),
  };
}

/**
 * The name of a clip made from a record, when none is given: the record's name, the game
 * and the steps, as in `claude-opus-5-5-vs-td-1ply-001-g15-s231-244`.
 *
 * @param record - The record file's path.
 * @param game - The game's index.
 * @param steps - The steps, as `231-244`, if any.
 */
export function defaultName(record: string, game: number, steps?: string): string {
  const stem = basename(record).replace(/\.jsonl(\.gz)?$/, "");
  return `${stem}-g${String(game)}${steps === undefined ? "" : `-s${steps}`}`;
}

const OPTIONS = {
  record: { type: "string" },
  game: { type: "string" },
  steps: { type: "string" },
  name: { type: "string" },
  hook: { type: "string" },
  viewer: { type: "string" },
  id: { type: "string" },
  all: { type: "boolean", default: false },
  width: { type: "string", default: String(FULL_WIDTH) },
  "no-webm": { type: "boolean", default: false },
} as const;

function read(argv: readonly string[]) {
  try {
    return parseArgs({ args: [...argv], options: OPTIONS, strict: true }).values;
  } catch (error) {
    throw new ClipArgumentError(error instanceof Error ? error.message : String(error));
  }
}

/**
 * Reads the command's arguments.
 *
 * @param argv - The arguments after the script's name.
 * @param manifest - The candidate clips `--id` and `--all` choose from.
 * @returns The clips to make, and how.
 * @throws ClipArgumentError when the arguments name no clip, or name one that does not exist.
 */
export function parseClipArguments(
  argv: readonly string[],
  manifest: readonly ManifestEntry[],
): ClipOptions {
  const values = read(argv);
  const width = Number(values.width);
  if (!Number.isInteger(width) || width < 100) {
    throw new ClipArgumentError(
      `--width is a whole number of pixels, not ${values.width}`,
    );
  }
  const common = { width, webm: !values["no-webm"] };
  if (values.all) {
    return { ...common, requests: manifest.map(fromManifest) };
  }
  if (values.id !== undefined) {
    const requests = values.id
      .split(/[,\s]+/)
      .filter((id) => id !== "")
      .map((id) => {
        const entry = manifest.find((candidate) => candidate.id === id);
        if (entry === undefined) {
          const known = manifest.map((candidate) => candidate.id).join(", ");
          throw new ClipArgumentError(
            `no candidate clip named ${id}; the manifest has ${known}`,
          );
        }
        return fromManifest(entry);
      });
    return { ...common, requests };
  }
  if (values.record === undefined || values.game === undefined) {
    throw new ClipArgumentError(
      "name a clip: RECORD=... GAME=... [MOVES=a-b], or ID=... for a candidate (make clips makes them all)",
    );
  }
  const game = Number(values.game);
  if (!Number.isInteger(game) || game < 0) {
    throw new ClipArgumentError(
      `GAME is the game's index in the record, not ${values.game}`,
    );
  }
  return {
    ...common,
    requests: [
      {
        name: values.name ?? defaultName(values.record, game, values.steps),
        record: values.record,
        game,
        ...(values.steps === undefined ? {} : { steps: values.steps }),
        ...(values.hook === undefined ? {} : { hook: values.hook }),
        ...(values.viewer === undefined ? {} : { viewer: side(values.viewer) }),
      },
    ],
  };
}
