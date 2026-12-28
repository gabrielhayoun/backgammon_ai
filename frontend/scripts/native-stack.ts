// The parts of `make e2e-native` (BG-85) that have logic: what each service of the stack
// is given, which browsers run, and how the services are started, waited for and stopped.
// `e2e-native.ts` strings them together. They live apart so that they are tested: the
// run's one promise, that everything it started is stopped, even on failure, is a
// property of `Services`.
//
// The stack is the one of `compose.e2e.yaml` without containers: the app serving the
// production build, and, when a database is given, the fake Anthropic API and the
// operator's bridge, each on its own free port of the loopback address.

import { type ChildProcess, spawn } from "node:child_process";
import { closeSync, mkdirSync, openSync } from "node:fs";
import { createServer } from "node:net";
import { join } from "node:path";

import { stopServer } from "./app-server.ts";

/** An environment: names and values, none missing. */
export type Environment = Readonly<Record<string, string>>;

/** The prefixes of the settings that the stack takes from nowhere but this file. */
const PINNED_PREFIXES = ["BG_", "ANTHROPIC_", "OPENAI_", "E2E_"];

/**
 * The `E2E_` flags that choose what a spec does, not how the platform is set: they go on to
 * Playwright, though the cleaned environment drops every `E2E_` name. `E2E_FULL_MATCH=1`
 * turns on the spec that plays a whole 5-point match (BG-81).
 */
const SPEC_FLAGS = ["E2E_FULL_MATCH"];

/**
 * The spec flags that this machine's environment sets.
 *
 * @param env - Usually `process.env`.
 * @returns Each of {@link SPEC_FLAGS} that has a value, and nothing else.
 */
export function specFlags(env: NodeJS.ProcessEnv): Environment {
  return Object.fromEntries(
    SPEC_FLAGS.flatMap((name): [string, string][] => {
      const value = env[name];
      return value === undefined || value === "" ? [] : [[name, value]];
    }),
  );
}

/**
 * The environment without this machine's settings of the platform: nothing from the
 * shell or a `.env` (a real key, a database) can reach the stack, as in `compose.e2e.yaml`.
 *
 * @param env - Usually `process.env`.
 * @returns What is left: `PATH`, `HOME` and the rest of the system's own.
 */
export function cleanEnvironment(env: NodeJS.ProcessEnv): Environment {
  return Object.fromEntries(
    Object.entries(env).filter(
      (entry): entry is [string, string] =>
        entry[1] !== undefined &&
        !PINNED_PREFIXES.some((prefix) => entry[0].startsWith(prefix)),
    ),
  );
}

/** The ports of the three services, on `127.0.0.1`. */
export interface Ports {
  readonly app: number;
  readonly fake: number;
  readonly operator: number;
}

/** What each process of the run is given. */
export interface StackSettings {
  /** The app, serving the production build. */
  readonly app: Environment;
  /** The fake Anthropic API; none without a database. */
  readonly fake: Environment | undefined;
  /** The operator's bridge; none without a database. */
  readonly operator: Environment | undefined;
  /** Playwright, which reads where the stack answers. */
  readonly playwright: Environment;
}

/**
 * The settings of every process, as `compose.e2e.yaml` gives them to its services.
 *
 * @param options.base - The environment to start from, already cleaned.
 * @param options.ports - Where the services listen.
 * @param options.staticDir - The production build, which the app serves.
 * @param options.databaseUrl - A migrated database for the app and the operator; without
 *   it the app keeps everything in memory, and no model, fake or bridge is set up.
 * @returns The environment of each process.
 */
export function stackSettings(options: {
  readonly base: Environment;
  readonly ports: Ports;
  readonly staticDir: string;
  readonly databaseUrl?: string;
}): StackSettings {
  const { base, ports, staticDir, databaseUrl } = options;
  const origin = `http://localhost:${String(ports.app)}`;
  const fake = `http://127.0.0.1:${String(ports.fake)}`;
  const operator = `http://127.0.0.1:${String(ports.operator)}`;
  const app: Record<string, string> = {
    ...base,
    BG_ENV: "development",
    BG_COOKIE_SECURE: "false",
    BG_ALLOWED_ORIGINS: `${origin},http://127.0.0.1:${String(ports.app)}`,
    BG_STATIC_DIR: staticDir,
    // Every test is a new guest from one address, and the arena has room for an
    // exhibition per profile at once, each decision taking 0.3 s (compose.e2e.yaml).
    BG_GUEST_SESSIONS_PER_HOUR: "1000",
    BG_ARENA_MATCHES: "8",
    BG_ARENA_PACE: "0.3",
  };
  if (databaseUrl === undefined) {
    return {
      app,
      fake: undefined,
      operator: undefined,
      playwright: { ...base, E2E_BASE_URL: origin },
    };
  }
  return {
    app: {
      ...app,
      BG_DATABASE_URL: databaseUrl,
      // Claude plays through the fake with a dummy key, within a budget of 2 dollars.
      BG_ANTHROPIC_API_KEY: "fake-key-for-the-e2e-stack",
      ANTHROPIC_BASE_URL: fake,
      BG_CLAUDE_KILL_SWITCH: "false",
      BG_LLM_DAILY_BUDGET_USD: "2",
    },
    fake: {
      ...base,
      FAKE_ANTHROPIC_HOST: "127.0.0.1",
      FAKE_ANTHROPIC_PORT: String(ports.fake),
    },
    operator: {
      ...base,
      BG_DATABASE_URL: databaseUrl,
      BG_LLM_DAILY_BUDGET_USD: "2",
      E2E_OPERATOR_HOST: "127.0.0.1",
      E2E_OPERATOR_PORT: String(ports.operator),
    },
    playwright: {
      ...base,
      E2E_BASE_URL: origin,
      E2E_FAKE_ANTHROPIC_URL: fake,
      E2E_OPERATOR_URL: operator,
    },
  };
}

/** The browser that runs by default: Playwright launches Chromium muted. */
export const DEFAULT_BROWSER = "chromium";

/**
 * Chooses the Playwright projects of the run.
 *
 * By default: Chromium alone, and the operator's specs when there is a database.
 * Chromium is the one browser that Playwright launches muted: headless WebKit and
 * Firefox play the game's Web Audio sounds aloud, through this machine's speakers, so
 * they run only when asked for. `requested` (`E2E_PROJECTS`) names projects instead,
 * `all` meaning every browser profile (and the operator's project with a database).
 *
 * @param options.profiles - The names of the browser profiles.
 * @param options.database - Whether a database is given.
 * @param options.requested - Comma-separated project names, or `all`, if the caller chose.
 * @throws Error when a name is no project, or the operator's project has no database.
 */
export function chooseProjects(options: {
  readonly profiles: readonly string[];
  readonly database: boolean;
  readonly requested?: string;
}): string[] {
  const { profiles, database, requested } = options;
  const known = [...profiles, "operator"];
  const operator = database ? ["operator"] : [];
  const named = (requested ?? "")
    .split(",")
    .map((name) => name.trim())
    .filter((name) => name !== "");
  if (named.length === 1 && named[0] === "all") {
    return [...profiles, ...operator];
  }
  if (named.length === 0) {
    return [DEFAULT_BROWSER, ...operator];
  }
  const unknown = named.find((name) => !known.includes(name));
  if (unknown !== undefined) {
    throw new Error(
      `E2E_PROJECTS names ${unknown}; the projects are ${known.join(", ")}, or all`,
    );
  }
  if (named.includes("operator") && !database) {
    throw new Error("the operator project needs a database: set E2E_DATABASE_URL");
  }
  return named;
}

/**
 * The arguments of `npx`: Playwright on the stack's config and the chosen projects.
 *
 * @param projects - What {@link chooseProjects} chose.
 * @param passthrough - What the caller added (`ARGS`): specs, `--workers=2`. A
 *   `--project` of its own replaces the chosen ones.
 * @param extra - Options of this invocation, put before the caller's.
 */
export function playwrightArguments(
  projects: readonly string[],
  passthrough: readonly string[],
  extra: readonly string[] = [],
): string[] {
  const named = passthrough.some((argument) => argument.startsWith("--project"));
  return [
    "playwright",
    "test",
    "--config",
    "playwright.stack.config.ts",
    ...(named ? [] : projects.map((project) => `--project=${project}`)),
    ...extra,
    ...passthrough,
  ];
}

/**
 * The invocations of Playwright that a run makes, in order.
 *
 * The operator's project depends on every browser profile (no spec may play Claude while
 * it changes what every guest sees), and Playwright runs a project's dependencies with
 * it: `--project=chromium --project=operator` would also run WebKit and Firefox, the two
 * browsers that play the game's sounds aloud, which a default run keeps off (BG-81 found
 * it). When some profile is not chosen, the operator's project therefore runs alone and
 * after the browsers, with `--no-deps`. A project the caller names in `passthrough` is
 * the caller's choice, and the run is one invocation.
 *
 * @param projects - What {@link chooseProjects} chose.
 * @param profiles - The names of the browser profiles.
 * @param passthrough - What the caller added (`ARGS`).
 */
export function playwrightRuns(
  projects: readonly string[],
  profiles: readonly string[],
  passthrough: readonly string[],
): string[][] {
  const browsers = projects.filter((name) => name !== "operator");
  const named = passthrough.some((argument) => argument.startsWith("--project"));
  const dependenciesChosen = profiles.every((name) => browsers.includes(name));
  if (!projects.includes("operator") || named || dependenciesChosen) {
    return [playwrightArguments(projects, passthrough)];
  }
  // A spec filter may match nothing among the operator's specs, which is no failure.
  const operator = playwrightArguments(["operator"], passthrough, [
    "--no-deps",
    "--pass-with-no-tests",
  ]);
  return browsers.length === 0
    ? [operator]
    : [playwrightArguments(browsers, passthrough), operator];
}

/**
 * Asks the operating system for a port on the loopback address that nothing uses, so
 * that a run clashes with nothing already listening on this machine.
 */
export function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const probe = createServer();
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const address = probe.address();
      const port = typeof address === "object" && address !== null ? address.port : 0;
      probe.close(() => {
        resolve(port);
      });
    });
  });
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((done) => setTimeout(done, milliseconds));
}

interface Running {
  readonly name: string;
  readonly child: ChildProcess;
  readonly log: string;
  failure: string | undefined;
}

/**
 * The processes a run starts, which it stops, last started first, whatever happens.
 * Each one's output goes to a log file in `logDir`, which an error names.
 */
export class Services {
  private readonly logDir: string;
  private running: Running[] = [];

  /** @param logDir - Where each service's log is written; made if it is not there. */
  constructor(logDir: string) {
    this.logDir = logDir;
  }

  /** The services started and not yet stopped, in the order they started. */
  names(): string[] {
    return this.running.map(({ name }) => name);
  }

  /**
   * Starts a program with exactly the environment given: nothing of this process's.
   *
   * @param name - What the logs and the errors call it.
   * @param command - The program.
   * @param args - Its arguments.
   * @param options - Its working folder and environment.
   */
  start(
    name: string,
    command: string,
    args: readonly string[],
    options: { readonly cwd: string; readonly env: Environment },
  ): void {
    mkdirSync(this.logDir, { recursive: true });
    const log = join(this.logDir, `${name}.log`);
    const descriptor = openSync(log, "w");
    const child = spawn(command, [...args], {
      cwd: options.cwd,
      env: { ...options.env },
      stdio: ["ignore", descriptor, descriptor],
    });
    closeSync(descriptor);
    const entry: Running = { name, child, log, failure: undefined };
    child.once("error", (error) => {
      entry.failure = `${name} could not start (${error.message}); its log is ${log}`;
    });
    this.running.push(entry);
  }

  /**
   * Waits until a service answers its address with a success.
   *
   * @param name - The service, as {@link start} named it.
   * @param url - What to ask.
   * @param seconds - How long to wait; two minutes by default.
   * @throws Error when it exits or cannot start first, or does not answer in time.
   */
  async untilHealthy(name: string, url: string, seconds = 120): Promise<void> {
    const entry = this.find(name);
    const deadline = Date.now() + seconds * 1000;
    while (Date.now() < deadline) {
      this.refuseIfDead(entry);
      try {
        if ((await fetch(url)).ok) {
          return;
        }
      } catch {
        // Not up yet.
      }
      await sleep(250);
    }
    this.refuseIfDead(entry);
    throw new Error(
      `${name} did not answer within ${String(seconds)} s at ${url}; its log is ${entry.log}`,
    );
  }

  /**
   * Waits until a service has exited, which is how a one-shot program ends.
   *
   * @param name - The service, as {@link start} named it.
   * @param seconds - How long to wait.
   * @throws Error when it is still running after that.
   */
  async untilExit(name: string, seconds: number): Promise<void> {
    const { child } = this.find(name);
    const deadline = Date.now() + seconds * 1000;
    while (child.exitCode === null && child.signalCode === null) {
      if (Date.now() > deadline) {
        throw new Error(`${name} was still running after ${String(seconds)} s`);
      }
      await sleep(50);
    }
  }

  /**
   * Stops every service, the last started first, and forgets them: SIGTERM, then SIGKILL
   * for one that is still there after `graceMs`. It never throws, and it can be called
   * again.
   *
   * @param graceMs - How long each service has to exit after SIGTERM; 20 s by default.
   */
  async stopAll(graceMs = 20_000): Promise<void> {
    const stopping = [...this.running].reverse();
    this.running = [];
    for (const { child } of stopping) {
      if (child.pid !== undefined) {
        await stopServer(child, graceMs);
      }
    }
  }

  private find(name: string): Running {
    const found = this.running.find((entry) => entry.name === name);
    if (found === undefined) {
      throw new Error(`${name} was not started`);
    }
    return found;
  }

  private refuseIfDead(entry: Running): void {
    if (entry.failure !== undefined) {
      throw new Error(entry.failure);
    }
    const { child, name, log } = entry;
    if (child.exitCode !== null) {
      throw new Error(
        `${name} exited with code ${String(child.exitCode)} before it answered; its log is ${log}`,
      );
    }
    if (child.signalCode !== null) {
      throw new Error(
        `${name} was stopped by ${child.signalCode} before it answered; its log is ${log}`,
      );
    }
  }
}
