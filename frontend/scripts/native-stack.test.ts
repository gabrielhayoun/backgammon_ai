import { mkdtempSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, describe, expect, it } from "vitest";

import {
  chooseProjects,
  cleanEnvironment,
  freePort,
  playwrightArguments,
  playwrightRuns,
  Services,
  specFlags,
  stackSettings,
} from "./native-stack";

const PROFILES = ["chromium", "firefox", "webkit", "mobile-safari"];
const PORTS = { app: 8101, fake: 8102, operator: 8103 };
const DATABASE = "postgresql://backgammon@127.0.0.1:55440/bg_e2e_1_ab";

describe("cleanEnvironment", () => {
  it("leaves nothing of this machine's settings for the stack to pick up", () => {
    const clean = cleanEnvironment({
      PATH: "/usr/bin",
      HOME: "/home/me",
      BG_DATABASE_URL: "postgresql://secret",
      BG_ANTHROPIC_API_KEY: "sk-real",
      ANTHROPIC_API_KEY: "sk-real",
      ANTHROPIC_BASE_URL: "https://elsewhere",
      OPENAI_API_KEY: "sk-real",
      E2E_DATABASE_URL: "postgresql://admin",
      E2E_BASE_URL: "http://elsewhere",
    });

    expect(clean).toEqual({ PATH: "/usr/bin", HOME: "/home/me" });
  });

  it("drops the variables that are not set", () => {
    expect(cleanEnvironment({ PATH: "/usr/bin", GONE: undefined })).toEqual({
      PATH: "/usr/bin",
    });
  });
});

describe("stackSettings", () => {
  const base = { PATH: "/usr/bin" };

  it("serves the production build to one origin, with the settings of compose.e2e.yaml", () => {
    const { app } = stackSettings({ base, ports: PORTS, staticDir: "/repo/dist" });

    expect(app).toMatchObject({
      PATH: "/usr/bin",
      BG_ENV: "development",
      BG_COOKIE_SECURE: "false",
      BG_STATIC_DIR: "/repo/dist",
      BG_GUEST_SESSIONS_PER_HOUR: "1000",
      BG_ARENA_MATCHES: "8",
      BG_ARENA_PACE: "0.3",
    });
    expect(app.BG_ALLOWED_ORIGINS).toBe("http://localhost:8101,http://127.0.0.1:8101");
  });

  it("keeps everything in memory and calls no model when no database is given", () => {
    const settings = stackSettings({ base, ports: PORTS, staticDir: "/repo/dist" });

    expect(settings.app).not.toHaveProperty("BG_DATABASE_URL");
    expect(settings.app).not.toHaveProperty("BG_ANTHROPIC_API_KEY");
    expect(settings.app).not.toHaveProperty("ANTHROPIC_BASE_URL");
    expect(settings.fake).toBeUndefined();
    expect(settings.operator).toBeUndefined();
    expect(settings.playwright).toEqual({
      PATH: "/usr/bin",
      E2E_BASE_URL: "http://localhost:8101",
    });
  });

  it("with a database, plays Claude through the fake with a dummy key and a budget of 2 dollars", () => {
    const { app } = stackSettings({
      base,
      ports: PORTS,
      staticDir: "/repo/dist",
      databaseUrl: DATABASE,
    });

    expect(app).toMatchObject({
      BG_DATABASE_URL: DATABASE,
      BG_ANTHROPIC_API_KEY: "fake-key-for-the-e2e-stack",
      ANTHROPIC_BASE_URL: "http://127.0.0.1:8102",
      BG_CLAUDE_KILL_SWITCH: "false",
      BG_LLM_DAILY_BUDGET_USD: "2",
    });
  });

  it("with a database, starts the fake and the operator's bridge on their ports", () => {
    const settings = stackSettings({
      base,
      ports: PORTS,
      staticDir: "/repo/dist",
      databaseUrl: DATABASE,
    });

    expect(settings.fake).toEqual({
      PATH: "/usr/bin",
      FAKE_ANTHROPIC_HOST: "127.0.0.1",
      FAKE_ANTHROPIC_PORT: "8102",
    });
    expect(settings.operator).toEqual({
      PATH: "/usr/bin",
      BG_DATABASE_URL: DATABASE,
      BG_LLM_DAILY_BUDGET_USD: "2",
      E2E_OPERATOR_HOST: "127.0.0.1",
      E2E_OPERATOR_PORT: "8103",
    });
    expect(settings.playwright).toEqual({
      PATH: "/usr/bin",
      E2E_BASE_URL: "http://localhost:8101",
      E2E_FAKE_ANTHROPIC_URL: "http://127.0.0.1:8102",
      E2E_OPERATOR_URL: "http://127.0.0.1:8103",
    });
  });

  it("never hands the browsers the database's URL", () => {
    const { playwright } = stackSettings({
      base,
      ports: PORTS,
      staticDir: "/repo/dist",
      databaseUrl: DATABASE,
    });

    expect(JSON.stringify(playwright)).not.toContain("postgresql");
  });
});

describe("chooseProjects", () => {
  it("runs Chromium alone by default, the one browser that Playwright launches muted", () => {
    expect(chooseProjects({ profiles: PROFILES, database: false })).toEqual([
      "chromium",
    ]);
  });

  it("adds the operator's specs when there is a database, which they need", () => {
    expect(chooseProjects({ profiles: PROFILES, database: true })).toEqual([
      "chromium",
      "operator",
    ]);
  });

  it("runs the browsers that were asked for, and only those", () => {
    expect(
      chooseProjects({
        profiles: PROFILES,
        database: false,
        requested: "chromium, webkit",
      }),
    ).toEqual(["chromium", "webkit"]);
  });

  it("runs every browser, and the operator with a database, only when asked for all", () => {
    expect(
      chooseProjects({ profiles: PROFILES, database: false, requested: "all" }),
    ).toEqual(PROFILES);
    expect(
      chooseProjects({ profiles: PROFILES, database: true, requested: "all" }),
    ).toEqual([...PROFILES, "operator"]);
  });

  it("refuses a project that does not exist", () => {
    expect(() =>
      chooseProjects({ profiles: PROFILES, database: true, requested: "edge" }),
    ).toThrow(/edge/);
  });

  it("refuses the operator's project without a database", () => {
    expect(() =>
      chooseProjects({ profiles: PROFILES, database: false, requested: "operator" }),
    ).toThrow(/E2E_DATABASE_URL/);
  });
});

describe("playwrightArguments", () => {
  it("runs the stack config on the chosen projects", () => {
    expect(playwrightArguments(["chromium", "operator"], [])).toEqual([
      "playwright",
      "test",
      "--config",
      "playwright.stack.config.ts",
      "--project=chromium",
      "--project=operator",
    ]);
  });

  it("passes on what the caller added, such as the specs to run", () => {
    expect(
      playwrightArguments(["webkit"], ["keyboard", "--workers=2"]).slice(-3),
    ).toEqual(["--project=webkit", "keyboard", "--workers=2"]);
  });

  it("lets a project named by the caller replace the chosen ones", () => {
    const args = playwrightArguments(
      ["chromium", "webkit"],
      ["--project=webkit", "keyboard"],
    );

    expect(args.filter((argument) => argument.startsWith("--project"))).toEqual([
      "--project=webkit",
    ]);
  });
});

describe("specFlags", () => {
  it("lets the flag of the whole-match spec through, and no other setting", () => {
    expect(
      specFlags({
        E2E_FULL_MATCH: "1",
        E2E_DATABASE_URL: "postgresql://x",
        BG_ANTHROPIC_API_KEY: "k",
      }),
    ).toEqual({ E2E_FULL_MATCH: "1" });
  });

  it("is empty when the flag is unset or empty", () => {
    expect(specFlags({})).toEqual({});
    expect(specFlags({ E2E_FULL_MATCH: "" })).toEqual({});
  });
});

describe("playwrightRuns", () => {
  const optionsOf = (args: readonly string[]): string[] =>
    args.filter((argument) => argument.startsWith("--"));

  it("is one invocation when the run has no operator's project", () => {
    const runs = playwrightRuns(["chromium"], PROFILES, []);

    expect(runs).toHaveLength(1);
    expect(optionsOf(runs[0] ?? [])).toContain("--project=chromium");
  });

  it("runs the operator's project alone and after the browsers, so that its dependencies stay off", () => {
    const runs = playwrightRuns(["chromium", "operator"], PROFILES, []);

    expect(runs).toHaveLength(2);
    expect(optionsOf(runs[0] ?? [])).toEqual(["--config", "--project=chromium"]);
    expect(optionsOf(runs[1] ?? [])).toEqual([
      "--config",
      "--project=operator",
      "--no-deps",
      "--pass-with-no-tests",
    ]);
  });

  it("runs the operator's project alone when no browser is chosen with it", () => {
    const runs = playwrightRuns(["operator"], PROFILES, ["--workers=1"]);

    expect(runs).toHaveLength(1);
    expect(runs[0]).toContain("--no-deps");
    expect(runs[0]).toContain("--workers=1");
  });

  it("is one invocation when every browser the operator depends on is chosen", () => {
    expect(playwrightRuns([...PROFILES, "operator"], PROFILES, [])).toHaveLength(1);
  });

  it("is one invocation when the caller names a project", () => {
    const runs = playwrightRuns(["chromium", "operator"], PROFILES, [
      "--project=operator",
    ]);

    expect(runs).toHaveLength(1);
  });
});

describe("freePort", () => {
  it("gives a port that something can listen on at once", async () => {
    const port = await freePort();

    const server = createServer();
    await new Promise<void>((done) => server.listen(port, "127.0.0.1", done));
    await new Promise<void>((done) =>
      server.close(() => {
        done();
      }),
    );
    expect(port).toBeGreaterThan(1024);
  });
});

describe("Services", () => {
  const logDir = mkdtempSync(join(tmpdir(), "native-stack-"));
  const services = new Services(logDir);

  afterEach(async () => {
    await services.stopAll(200);
  });

  /** A node program that answers every request with 200 on a port, ignoring SIGTERM or not. */
  function answering(port: number, ignoreTerm: boolean): string[] {
    return [
      "-e",
      (ignoreTerm ? "process.on('SIGTERM', () => {});" : "") +
        `require('node:http').createServer((q, r) => r.end('ok')).listen(${String(port)}, '127.0.0.1');`,
    ];
  }

  it("waits until a service answers, and stops it", async () => {
    const port = await freePort();
    services.start("answering", process.execPath, answering(port, false), {
      cwd: logDir,
      env: {},
    });

    await services.untilHealthy("answering", `http://127.0.0.1:${String(port)}/`, 30);
    await services.stopAll(5_000);

    await expect(fetch(`http://127.0.0.1:${String(port)}/`)).rejects.toThrow();
  });

  it("fails at once, naming the service and its log, when one exits before it answers", async () => {
    services.start(
      "short-lived",
      process.execPath,
      ["-e", "console.error('boom'); process.exit(3)"],
      {
        cwd: logDir,
        env: {},
      },
    );

    await expect(
      services.untilHealthy("short-lived", "http://127.0.0.1:1/", 30),
    ).rejects.toThrow(/short-lived exited with code 3.*short-lived\.log/s);
    expect(readFileSync(join(logDir, "short-lived.log"), "utf8")).toContain("boom");
  });

  it("fails when a program cannot be started at all", async () => {
    services.start("missing", "no-such-program-for-bg-85", [], {
      cwd: logDir,
      env: {},
    });

    await expect(
      services.untilHealthy("missing", "http://127.0.0.1:1/", 30),
    ).rejects.toThrow(/missing could not start/);
  });

  it("gives up when a service never answers, and says how long it waited", async () => {
    const port = await freePort();
    services.start("silent", process.execPath, ["-e", "setInterval(() => {}, 1000)"], {
      cwd: logDir,
      env: {},
    });

    await expect(
      services.untilHealthy("silent", `http://127.0.0.1:${String(port)}/`, 1),
    ).rejects.toThrow(/did not answer within 1 s/);
  });

  it("kills a service that ignores SIGTERM once the grace time is over", async () => {
    const port = await freePort();
    services.start("stubborn", process.execPath, answering(port, true), {
      cwd: logDir,
      env: {},
    });
    await services.untilHealthy("stubborn", `http://127.0.0.1:${String(port)}/`, 30);

    const began = Date.now();
    await services.stopAll(300);

    expect(Date.now() - began).toBeLessThan(5_000);
    await expect(fetch(`http://127.0.0.1:${String(port)}/`)).rejects.toThrow();
  });

  it("stops every service, the last started first, and can be asked twice", async () => {
    const [one, two] = [await freePort(), await freePort()];
    services.start("one", process.execPath, answering(one, false), {
      cwd: logDir,
      env: {},
    });
    services.start("two", process.execPath, answering(two, false), {
      cwd: logDir,
      env: {},
    });
    await services.untilHealthy("one", `http://127.0.0.1:${String(one)}/`, 30);
    await services.untilHealthy("two", `http://127.0.0.1:${String(two)}/`, 30);

    expect(services.names()).toEqual(["one", "two"]);
    await services.stopAll(5_000);
    await services.stopAll(5_000);

    expect(services.names()).toEqual([]);
    await expect(fetch(`http://127.0.0.1:${String(one)}/`)).rejects.toThrow();
    await expect(fetch(`http://127.0.0.1:${String(two)}/`)).rejects.toThrow();
  });

  it("hands each service its own environment and nothing of the parent's", async () => {
    process.env.PARENT_ONLY_FOR_BG_85 = "secret";
    try {
      services.start(
        "env",
        process.execPath,
        ["-e", "console.log(Object.keys(process.env).sort().join(','))"],
        { cwd: logDir, env: { ONLY_THIS: "1" } },
      );

      await services.untilExit("env", 30);
    } finally {
      delete process.env.PARENT_ONLY_FOR_BG_85;
    }

    const names = readFileSync(join(logDir, "env.log"), "utf8").trim().split(",");
    expect(names).toContain("ONLY_THIS");
    expect(names).not.toContain("PARENT_ONLY_FOR_BG_85");
    expect(names).not.toContain("HOME");
  });
});
