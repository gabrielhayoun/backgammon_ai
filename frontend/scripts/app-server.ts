// The app, serving its production build, for the scripts that measure it (BG-77): `make
// lighthouse` and `make e2e-prod`. It is the server of the Docker image without Docker: the
// same process, `BG_STATIC_DIR` on `frontend/dist`, in memory, with development settings
// (a plain-HTTP cookie) and with nothing that could call a paid model.

import { type ChildProcess, spawn } from "node:child_process";
import { resolve } from "node:path";

const FRONTEND = resolve(import.meta.dirname, "..");
const ROOT = resolve(FRONTEND, "..");

/** Variables that would make the server use a database or call a paid model. */
const NEVER_INHERITED = [
  "BG_DATABASE_URL",
  "BG_ANTHROPIC_API_KEY",
  "BG_OPENAI_API_KEY",
];

function sleep(milliseconds: number): Promise<void> {
  return new Promise((done) => setTimeout(done, milliseconds));
}

/**
 * Waits until an address answers with a success.
 *
 * @param url - What to ask.
 * @param seconds - How long to wait before giving up; two minutes by default.
 * @throws Error when it does not answer in time.
 */
export async function untilAnswers(url: string, seconds = 120): Promise<void> {
  const deadline = Date.now() + seconds * 1000;
  while (Date.now() < deadline) {
    try {
      if ((await fetch(url)).ok) {
        return;
      }
    } catch {
      // The server is not up yet.
    }
    await sleep(500);
  }
  throw new Error(`${url} did not answer within ${String(seconds)} s`);
}

/**
 * Starts the app over `frontend/dist`, in memory, on a port. The caller stops it with
 * {@link stopServer}, and builds the frontend first.
 *
 * @param port - The port, on the loopback address.
 * @param settings - More `BG_*` settings, such as the arena's pace.
 * @returns The server's process.
 */
export function startServer(
  port: string,
  settings: Readonly<Record<string, string>> = {},
): ChildProcess {
  const inherited = Object.fromEntries(
    Object.entries(process.env).filter(([name]) => !NEVER_INHERITED.includes(name)),
  );
  const env: NodeJS.ProcessEnv = {
    ...inherited,
    BG_ENV: "development",
    BG_COOKIE_SECURE: "false",
    BG_ALLOWED_ORIGINS: `http://localhost:${port}`,
    BG_STATIC_DIR: resolve(FRONTEND, "dist"),
    ...settings,
  };
  return spawn(
    "uv",
    [
      "run",
      "uvicorn",
      "backgammon_server.main:create_app",
      "--factory",
      "--host",
      "127.0.0.1",
      "--port",
      port,
      "--no-access-log",
    ],
    { cwd: ROOT, env, stdio: "ignore" },
  );
}

/**
 * Stops a server {@link startServer} started, and waits for it to exit.
 *
 * @param server - The process.
 * @param graceMs - How long it has to exit after SIGTERM before SIGKILL; 20 s by default.
 */
export async function stopServer(
  server: ChildProcess,
  graceMs = 20_000,
): Promise<void> {
  if (server.exitCode !== null || server.signalCode !== null) {
    return;
  }
  const state = { stopped: false };
  const exited = new Promise<void>((done) => {
    server.once("exit", () => {
      state.stopped = true;
      done();
    });
  });
  server.kill("SIGTERM");
  await Promise.race([exited, sleep(graceMs)]);
  if (!state.stopped) {
    server.kill("SIGKILL");
  }
}
