// The operator's hands and the fake Anthropic API, for the acceptance specs (BG-72).
//
// M5's journeys include what the operator does on the command line: turn the Claude kill
// switch on, read the day's spend, issue a bot token and revoke it. Those are the commands
// of the server's image (`backgammon-bots`); the runner is the Playwright image, which has
// no Python, so the specs ask a small bridge that runs in the app's image and runs the real
// command (`backend/server/scripts/e2e_operator.py`, `compose.e2e.yaml`'s `operator`).
// The Claude bots call the fake Anthropic API (`e2e/fake-anthropic/server.ts`) instead of
// Anthropic's, through the SDK's own base-URL variable: the server knows nothing of it.
//
// Both are set up by the run that starts the stack, and named by two variables:
// `E2E_OPERATOR_URL` and `E2E_FAKE_ANTHROPIC_URL`. A run against a stack without them (the
// development stack of `make docker-up`) skips the specs that need them, with that reason.

const OPERATOR_URL = process.env.E2E_OPERATOR_URL ?? "";
const FAKE_URL = process.env.E2E_FAKE_ANTHROPIC_URL ?? "";

/** The reason the specs of a stack without the operator's bridge and the fake give. */
export const NO_FAKE_STACK =
  "this stack has no fake Anthropic API and no operator bridge (compose.e2e.yaml has)";

/** Whether the run's stack has the operator's bridge and the fake Anthropic API. */
export const HAS_FAKE_STACK = OPERATOR_URL !== "" && FAKE_URL !== "";

/** What a command of the operator printed, and how it ended. */
export interface OperatorResult {
  readonly status: number;
  readonly stdout: string;
  readonly stderr: string;
}

function isOperatorResult(value: unknown): value is OperatorResult {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    typeof value.status === "number" &&
    "stdout" in value &&
    typeof value.stdout === "string" &&
    "stderr" in value &&
    typeof value.stderr === "string"
  );
}

/**
 * Runs `backgammon-bots` with arguments, as the operator would on the command line.
 *
 * @param args - Such as `["llm", "off"]`.
 * @returns The command's exit status and output.
 */
export async function operator(...args: readonly string[]): Promise<OperatorResult> {
  const response = await fetch(`${OPERATOR_URL}/run`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ args }),
  });
  const body: unknown = await response.json();
  if (!response.ok || !isOperatorResult(body)) {
    throw new Error(
      `The operator's bridge refused ${args.join(" ")}: ${JSON.stringify(body)}`,
    );
  }
  return body;
}

/**
 * Runs a command of the operator's that must succeed.
 *
 * @param args - Such as `["llm", "on"]`.
 * @returns What it printed.
 */
export async function operatorSucceeds(
  ...args: readonly string[]
): Promise<OperatorResult> {
  const result = await operator(...args);
  if (result.status !== 0) {
    throw new Error(
      `backgammon-bots ${args.join(" ")} ended with ${String(result.status)}: ${result.stderr}`,
    );
  }
  return result;
}

/** What `backgammon-bots llm status` says, read as data. */
export interface LlmStatus {
  /** `on`, `off`, or `not set` (the environment's value is then the switch). */
  readonly switch: "on" | "off" | "not set";
  /** What the UTC day's paid calls cost so far, in US dollars. */
  readonly spentUsd: number;
  /** The day's budget, in US dollars. */
  readonly budgetUsd: number;
  /** The calls recorded today for each model, such as `claude-haiku-5-5`. */
  readonly calls: Readonly<Record<string, number>>;
}

/**
 * Reads the paid models' status the operator reads: the kill switch, the day's spend and
 * the calls of each model.
 *
 * @returns The status.
 */
export async function llmStatus(): Promise<LlmStatus> {
  const { stdout } = await operatorSucceeds("llm", "status");
  const switchLine = /^Kill switch: (on|off|not set)/m.exec(stdout);
  const spendLine = /^Spent on [\d-]+ \(UTC\): \$([\d.]+) of \$([\d.]+)/m.exec(stdout);
  if (switchLine?.[1] === undefined || spendLine === null) {
    throw new Error(`Unexpected output of llm status: ${stdout}`);
  }
  const calls: Record<string, number> = {};
  for (const match of stdout.matchAll(/^\s+\S+ (\S+): (\d+) calls?, \$/gm)) {
    calls[match[1] ?? ""] = Number(match[2]);
  }
  return {
    switch: switchLine[1] as LlmStatus["switch"],
    spentUsd: Number(spendLine[1]),
    budgetUsd: Number(spendLine[2]),
    calls,
  };
}

/** The fake Anthropic API's controls. */
export const fakeAnthropic = {
  /**
   * Makes the next reply report this many output tokens, once: a heavy call that spends
   * a day's budget.
   *
   * @param tokens - The output tokens of the next reply.
   */
  async nextReplyReports(tokens: number): Promise<void> {
    const response = await fetch(`${FAKE_URL}/control`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ output_tokens: tokens }),
    });
    if (!response.ok) {
      throw new Error(
        `The fake Anthropic API refused its control: ${await response.text()}`,
      );
    }
  },
  /**
   * Says how many calls the fake Anthropic API has answered.
   *
   * @returns The count.
   */
  async calls(): Promise<number> {
    const body = (await (await fetch(`${FAKE_URL}/calls`)).json()) as {
      readonly calls: number;
    };
    return body.calls;
  },
};
