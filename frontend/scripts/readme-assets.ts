// `make readme-assets` (BG-79, FR-507): the README's two images, made by the product itself.
//
// What it does, in order:
//   1. starts the app over the production build with seeded dice and a short arena pace
//      (`backend/server/scripts/serve_demo.py`, in memory, no paid model), on its own
//      port (`README_PORT`, 8179 by default);
//   2. starts the Vite dev server, whose board playground the strip of themes reads, on
//      its own port (`README_DEV_PORT`, 3179 by default);
//   3. runs the two Playwright specs of `e2e/readme/`, natively in Chromium: the demo's
//      screenshots, and one board in each of the six presets;
//   4. stops both servers, and composes the pictures with Pillow (`docs/assets/compose.py`)
//      into `docs/assets/readme-demo.webp` and `docs/assets/readme-themes.png`.
// The pictures and the manifest are in `frontend/readme-assets/` (git-ignored); the two
// images are the committed result. Settings (all optional): `README_SEED` (the dice's
// seed), `README_PORT`, `README_DEV_PORT`. Arguments name the steps to run: `demo`,
// `themes`, `compose`; all three by default.

import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { resolve } from "node:path";

import { stopServer, untilAnswers } from "./app-server.ts";

const FRONTEND = resolve(import.meta.dirname, "..");
const ROOT = resolve(FRONTEND, "..");

/** The dice's seed of the committed demo: the match in it has a hit early and a double. */
const SEED = process.env.README_SEED ?? "1";
const PORT = process.env.README_PORT ?? "8179";
const DEV_PORT = process.env.README_DEV_PORT ?? "3179";
const STEPS = ["demo", "themes", "compose"] as const;
type Step = (typeof STEPS)[number];

/** Seconds per decision of the arena: short, and long enough for a picture to be exact. */
const ARENA_PACE = "0.6";

function log(message: string): void {
  process.stdout.write(`${message}\n`);
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((done) => setTimeout(done, milliseconds));
}

/**
 * Starts the app with seeded dice. It stops when its standard input closes.
 *
 * @returns The server's process.
 */
function startDemoServer(): ChildProcess {
  const inherited = Object.fromEntries(
    Object.entries(process.env).filter(
      ([name]) => !["BG_DATABASE_URL", "BG_ANTHROPIC_API_KEY"].includes(name),
    ),
  );
  return spawn(
    "uv",
    [
      "run",
      "python",
      "backend/server/scripts/serve_demo.py",
      "--port",
      PORT,
      "--seed",
      SEED,
    ],
    {
      cwd: ROOT,
      env: {
        ...inherited,
        BG_ENV: "development",
        BG_COOKIE_SECURE: "false",
        BG_ALLOWED_ORIGINS: `http://localhost:${PORT}`,
        BG_STATIC_DIR: resolve(FRONTEND, "dist"),
        BG_ARENA_PACE: ARENA_PACE,
        BG_LOG_LEVEL: "WARNING",
      },
      stdio: ["pipe", "ignore", "inherit"],
    },
  );
}

/** Stops the app by closing its standard input, and by a signal if it does not exit. */
async function stopDemoServer(server: ChildProcess): Promise<void> {
  if (server.exitCode !== null) {
    return;
  }
  const exited = new Promise<void>((done) => {
    server.once("exit", () => {
      done();
    });
  });
  server.stdin?.end();
  await Promise.race([exited, sleep(20_000)]);
  await stopServer(server);
}

/** Starts the Vite dev server, which serves the board playground. */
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

/** Runs the Playwright specs of a step, and returns the exit status. */
function playwright(spec: string, environment: NodeJS.ProcessEnv): number {
  const done = spawnSync(
    "npx",
    ["playwright", "test", "--config", "playwright.readme.config.ts", spec],
    { cwd: FRONTEND, env: { ...process.env, ...environment }, stdio: "inherit" },
  );
  return done.status ?? 1;
}

function compose(): number {
  const done = spawnSync("uv", ["run", "python", "docs/assets/compose.py"], {
    cwd: ROOT,
    stdio: "inherit",
  });
  return done.status ?? 1;
}

const wanted = process.argv.slice(2);
const unknown = wanted.filter((name) => !STEPS.includes(name as Step));
if (unknown.length > 0) {
  log(
    `readme-assets: no step named ${unknown.join(", ")}; choose from ${STEPS.join(", ")}`,
  );
  process.exit(2);
}
const steps = wanted.length === 0 ? STEPS : (wanted as readonly Step[]);

let status = 0;
let app: ChildProcess | null = null;
let playground: ChildProcess | null = null;
try {
  if (steps.includes("demo")) {
    app = startDemoServer();
    await untilAnswers(`http://localhost:${PORT}/api/v1/health`);
    log(`the demo, from seed ${SEED}`);
    status ||= playwright("demo", { E2E_BASE_URL: `http://localhost:${PORT}` });
  }
  if (steps.includes("themes") && status === 0) {
    playground = startPlayground();
    await untilAnswers(`http://localhost:${DEV_PORT}/dev/playground`);
    log("the strip of the themes");
    status ||= playwright("themes", {
      E2E_PLAYGROUND_URL: `http://localhost:${DEV_PORT}`,
    });
  }
} finally {
  if (app !== null) {
    await stopDemoServer(app);
  }
  if (playground !== null) {
    await stopServer(playground);
  }
}
if (steps.includes("compose") && status === 0) {
  status ||= compose();
}
process.exitCode = status;
