// `make e2e-native` (BG-85): the stack suite, all of it, with no Docker. It is what
// `make e2e-stack` runs in containers (`compose.e2e.yaml`), run as processes on this
// machine, against the production build that the app serves:
//
//   1. the app (`BG_STATIC_DIR` on `frontend/dist`), in memory, or on a PostgreSQL
//      database when `E2E_DATABASE_URL` names a server;
//   2. with a database, also the fake Anthropic API and the operator's bridge, with the
//      settings `compose.e2e.yaml` gives them: Claude plays with scripted replies and a
//      dummy key, so nothing is spent and no key is needed;
//   3. Playwright, on the stack config: Chromium and, with a database, the operator's
//      specs. Chromium is the one browser that Playwright launches muted: headless WebKit
//      and Firefox play the game's Web Audio sounds aloud through this machine's
//      speakers, so they run only on request (`E2E_PROJECTS=chromium,webkit`, or `all`).
//      Every context also starts with the app's sound preference off (`e2e/support/
//      sound.ts`), which is verified in Chromium only.
//
// `E2E_DATABASE_URL` is the URL of the maintenance database of a PostgreSQL server that
// runs already (`make db-local-up` prints one as BG_TEST_DATABASE_URL). The run makes a
// database of its own on it, `bg_e2e_<process>_<random>`, migrated, and drops that one at
// the end: no other database is touched. The URL is a secret, and is passed to the
// processes in their environment, never on a command line or in the output.
//
// Every port is one the operating system says is free, so nothing already listening on
// this machine clashes with the run. Everything the run starts is stopped when it ends,
// by success, failure or an interrupt. Each service's output is in
// `frontend/stack-results/native/<service>.log` (git-ignored). Settings: `E2E_DATABASE_URL`,
// `E2E_PROJECTS` (such as `chromium,webkit`, or `all`, to run those instead), and the arguments,
// which go to Playwright: `npm run e2e:native -- keyboard --workers=2`.

import { spawn, spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";

import { BROWSER_PROFILES } from "../e2e/support/profiles.ts";
import {
  chooseProjects,
  cleanEnvironment,
  type Environment,
  freePort,
  playwrightRuns,
  Services,
  specFlags,
  stackSettings,
} from "./native-stack.ts";

const FRONTEND = resolve(import.meta.dirname, "..");
const ROOT = resolve(FRONTEND, "..");
const DIST = resolve(FRONTEND, "dist");
const SCRATCH = resolve(ROOT, "backend/server/scripts/scratch_database.py");

/** Three ports that differ, each free at the time it was asked for. */
async function threePorts(): Promise<{ app: number; fake: number; operator: number }> {
  const taken = new Set<number>();
  const next = async (): Promise<number> => {
    for (;;) {
      const port = await freePort();
      if (!taken.has(port)) {
        taken.add(port);
        return port;
      }
    }
  };
  return { app: await next(), fake: await next(), operator: await next() };
}

/** Runs the scratch-database command, which reads the server's URL from its environment. */
function scratchCommand(
  adminUrl: string,
  base: Environment,
  ...args: string[]
): { status: number; stdout: string } {
  const done = spawnSync("uv", ["run", "python", SCRATCH, ...args], {
    cwd: ROOT,
    env: { ...base, E2E_DATABASE_URL: adminUrl },
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"],
  });
  return { status: done.status ?? 1, stdout: done.stdout };
}

/** Runs Playwright with the arguments, and resolves with its exit status. */
function runPlaywright(args: readonly string[], env: Environment): Promise<number> {
  const playwright = spawn("npx", [...args], {
    cwd: FRONTEND,
    env: { ...env },
    stdio: "inherit",
  });
  return new Promise<number>((done) => {
    playwright.once("error", (error) => {
      console.error(`e2e-native: Playwright could not start: ${error.message}`);
      done(1);
    });
    playwright.once("exit", (code) => {
      done(code ?? 1);
    });
  });
}

async function main(): Promise<number> {
  if (!existsSync(resolve(DIST, "index.html"))) {
    throw new Error(
      "frontend/dist has no build: run `make e2e-native`, which builds first",
    );
  }
  const base = cleanEnvironment(process.env);
  const adminUrl = (process.env.E2E_DATABASE_URL ?? "").trim();
  const services = new Services(resolve(FRONTEND, "stack-results", "native"));
  const state: { scratch: string | undefined; cleaning: Promise<void> | undefined } = {
    scratch: undefined,
    cleaning: undefined,
  };

  /** Stops everything this run started and drops its database, once. */
  const cleanUp = (): Promise<void> => {
    state.cleaning ??= (async () => {
      await services.stopAll();
      if (state.scratch !== undefined) {
        const dropped = scratchCommand(adminUrl, base, "drop", state.scratch);
        if (dropped.status !== 0) {
          console.error(`e2e-native: database ${state.scratch} was not dropped`);
        }
      }
    })();
    return state.cleaning;
  };
  for (const signal of ["SIGINT", "SIGTERM"] as const) {
    process.once(signal, () => {
      void cleanUp().finally(() => process.exit(signal === "SIGINT" ? 130 : 143));
    });
  }

  try {
    let databaseUrl: string | undefined;
    if (adminUrl !== "") {
      const made = scratchCommand(adminUrl, base, "create");
      if (made.status !== 0) {
        throw new Error(
          "the scratch database could not be made on E2E_DATABASE_URL's server",
        );
      }
      databaseUrl = made.stdout.trim();
      state.scratch = new URL(databaseUrl).pathname.slice(1);
      console.log(`e2e-native: PostgreSQL, scratch database ${state.scratch}`);
    } else {
      console.log(
        "e2e-native: in memory (E2E_DATABASE_URL names a server to use PostgreSQL)",
      );
    }

    const ports = await threePorts();
    const settings = stackSettings({
      base,
      ports,
      staticDir: DIST,
      ...(databaseUrl === undefined ? {} : { databaseUrl }),
    });
    if (settings.fake !== undefined) {
      services.start(
        "fake-anthropic",
        process.execPath,
        ["e2e/fake-anthropic/server.ts"],
        {
          cwd: FRONTEND,
          env: settings.fake,
        },
      );
    }
    if (settings.operator !== undefined) {
      services.start(
        "operator",
        "uv",
        ["run", "python", "backend/server/scripts/e2e_operator.py"],
        { cwd: ROOT, env: settings.operator },
      );
    }
    services.start(
      "app",
      "uv",
      [
        "run",
        "uvicorn",
        "backgammon_server.main:create_app",
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        String(ports.app),
        "--no-access-log",
      ],
      { cwd: ROOT, env: settings.app },
    );
    if (settings.fake !== undefined) {
      await services.untilHealthy(
        "fake-anthropic",
        `http://127.0.0.1:${String(ports.fake)}/health`,
      );
      await services.untilHealthy(
        "operator",
        `http://127.0.0.1:${String(ports.operator)}/health`,
      );
    }
    await services.untilHealthy(
      "app",
      `http://127.0.0.1:${String(ports.app)}/api/v1/health`,
    );

    const requested = process.env.E2E_PROJECTS;
    const projects = chooseProjects({
      profiles: BROWSER_PROFILES.map(({ name }) => name),
      database: databaseUrl !== undefined,
      ...(requested ? { requested } : {}),
    });
    console.log(`e2e-native: projects ${projects.join(", ")}`);
    if (projects.some((name) => name !== "chromium" && name !== "operator")) {
      console.log(
        "e2e-native: WebKit and Firefox are not muted by Playwright and may play the " +
          "game's sounds aloud",
      );
    }

    let status = 0;
    for (const args of playwrightRuns(
      projects,
      BROWSER_PROFILES.map(({ name }) => name),
      process.argv.slice(2),
    )) {
      const code = await runPlaywright(args, {
        ...settings.playwright,
        ...specFlags(process.env),
      });
      status = status === 0 ? code : status;
    }
    return status;
  } finally {
    await cleanUp();
  }
}

process.exitCode = await main().catch((error: unknown) => {
  console.error(
    `e2e-native: ${error instanceof Error ? error.message : String(error)}`,
  );
  return 1;
});
