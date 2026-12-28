// `make clip` and `make clips` (BG-89): short vertical clips of the recorded games, made by
// the product itself.
//
// What it does, for each clip, in order:
//   1. reads the record with the engine and writes the clip's data (the positions after
//      each checker move, the dice, the models' comments): `backend/ai/scripts/clip_data.py`;
//   2. starts the Vite dev server (once, on its own port: `CLIP_DEV_PORT`, 3189 by default)
//      and draws each position on the app's real board, in muted headless Chromium
//      (`e2e/clip/boards.spec.ts`);
//   3. lays the pictures out with Pillow, 1080 x 1920, and writes the animated WebP, the
//      cover and the frames: `backend/ai/scripts/compose_clip.py`;
//   4. records the composed pictures to a WebM with Playwright's own video recorder
//      (`e2e/clip/video.spec.ts`), unless `--no-webm`.
// Everything is written to `frontend/clips/<name>/`, which is git-ignored: the files are
// large, and nothing is uploaded. Arguments: see `clip-args.ts`.

import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, statSync } from "node:fs";
import { resolve } from "node:path";

import { stopServer, untilAnswers } from "./app-server.ts";
import {
  ClipArgumentError,
  type ClipOptions,
  type ClipRequest,
  type ManifestEntry,
  parseClipArguments,
} from "./clip-args.ts";

const FRONTEND = resolve(import.meta.dirname, "..");
const ROOT = resolve(FRONTEND, "..");
const MANIFEST = resolve(ROOT, ".knowledge/03-ai/extras/shareable-clips/clips.json");
const CLIPS = resolve(FRONTEND, "clips");
const SCRIPTS = resolve(ROOT, "backend/ai/scripts");
const DEV_PORT = process.env.CLIP_DEV_PORT ?? "3189";

function log(message: string): void {
  process.stdout.write(`${message}\n`);
}

function readManifest(): readonly ManifestEntry[] {
  if (!existsSync(MANIFEST)) {
    return [];
  }
  const { clips } = JSON.parse(readFileSync(MANIFEST, "utf-8")) as {
    clips: ManifestEntry[];
  };
  return clips;
}

/** Runs a command from the repository's root; the exit status. */
function run(command: string, args: readonly string[], cwd = ROOT, env = {}): number {
  const done = spawnSync(command, [...args], {
    cwd,
    env: { ...process.env, ...env },
    stdio: "inherit",
  });
  return done.status ?? 1;
}

function python(script: string, args: readonly string[]): number {
  return run("uv", ["run", "python", resolve(SCRIPTS, script), ...args]);
}

function playwright(spec: string, environment: Record<string, string>): number {
  return run(
    "npx",
    ["playwright", "test", "--config", "playwright.clip.config.ts", spec],
    FRONTEND,
    environment,
  );
}

function startPlayground(): ChildProcess {
  return spawn(
    process.execPath,
    [
      resolve(FRONTEND, "node_modules/vite/bin/vite.js"),
      "--port",
      DEV_PORT,
      "--strictPort",
    ],
    { cwd: FRONTEND, stdio: "ignore" },
  );
}

function size(path: string): string {
  return existsSync(path)
    ? `${String(Math.round(statSync(path).size / 1024))} KB`
    : "none";
}

/** Makes one clip, in `frontend/clips/<name>/`; the exit status. */
async function makeClip(
  request: ClipRequest,
  options: ClipOptions,
  folder: string,
  board: () => Promise<void>,
): Promise<number> {
  mkdirSync(folder, { recursive: true });
  const data = resolve(folder, "clip.json");
  log(`\n== ${request.name}`);
  let status = python("clip_data.py", [
    resolve(ROOT, request.record),
    "--game",
    String(request.game),
    "--out",
    data,
    ...(request.steps === undefined ? [] : ["--steps", request.steps]),
    ...(request.hook === undefined ? [] : ["--hook", request.hook]),
    ...(request.viewer === undefined ? [] : ["--viewer", request.viewer]),
  ]);
  if (status !== 0) {
    return status;
  }
  await board();
  const environment = {
    CLIP_DIR: folder,
    CLIP_NAME: request.name,
    CLIP_WIDTH: String(options.width),
    CLIP_URL: `http://localhost:${DEV_PORT}`,
  };
  status = playwright("boards", environment);
  status ||= python("compose_clip.py", [
    data,
    "--boards",
    resolve(folder, "boards"),
    "--out",
    folder,
    "--width",
    String(options.width),
    "--name",
    request.name,
  ]);
  if (status === 0 && options.webm) {
    status = playwright("video", environment);
  }
  return status;
}

let options: ClipOptions;
try {
  options = parseClipArguments(process.argv.slice(2), readManifest());
} catch (error) {
  if (error instanceof ClipArgumentError || error instanceof TypeError) {
    log(`clip: ${error.message}`);
    process.exit(2);
  }
  throw error;
}

const dev: { server: ChildProcess | null } = { server: null };
/** Starts the dev server the first time a board is needed. */
async function board(): Promise<void> {
  if (dev.server === null) {
    dev.server = startPlayground();
    await untilAnswers(`http://localhost:${DEV_PORT}/dev/clip`);
  }
}

let status = 0;
try {
  for (const request of options.requests) {
    const folder = resolve(CLIPS, request.name);
    status = await makeClip(request, options, folder, board);
    if (status !== 0) {
      log(`clip: ${request.name} failed`);
      break;
    }
    log(
      `   ${request.name}.webp ${size(resolve(folder, `${request.name}.webp`))}, ` +
        `${request.name}.webm ${size(resolve(folder, `${request.name}.webm`))}  ` +
        `-> ${folder}`,
    );
  }
} finally {
  if (dev.server !== null) {
    await stopServer(dev.server);
  }
}
process.exitCode = status;
