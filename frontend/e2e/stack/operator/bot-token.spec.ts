import { execFile } from "node:child_process";
import { promisify } from "node:util";

import { type APIRequestContext, expect, test } from "@playwright/test";

import { randomCommandId } from "../../../src/shared/ws/command-id";
import {
  HAS_FAKE_STACK,
  NO_FAKE_STACK,
  operatorSucceeds,
} from "../../support/operator";

// UAT-24 (BG-72; BG-49's commands, BG-50's Bot API, BG-51's SDK): the operator registers an
// outside bot and issues it a token on the command line; the bot plays its first move
// with it; the operator revokes the token; the next request is refused at once. The token
// is read from the command's own output, the secret alone on standard output, and the
// specs never print it.
//
// The Bot API is spoken here by plain requests, as any client's: start a match against the
// Random bot, wait for the decision the bot owes, answer it. When the run can reach the
// SDK's example bot (`E2E_SDK_BOT`, the native run; the runner's image has no Python), the
// example bot plays too, a match of one point with the same token, and is refused after
// the revocation.

test.skip(!HAS_FAKE_STACK, NO_FAKE_STACK);

const run = promisify(execFile);

const BOT_API = "/api/v1/bot";

interface Decision {
  readonly match_id: string;
  readonly turn_id: number;
  readonly kind: string;
  readonly plays: readonly { readonly id: number }[] | null;
}

function bearer(token: string): Record<string, string> {
  return { authorization: `Bearer ${token}` };
}

/** Answers the decisions the bot owes until one play is made: its first move. */
async function playTheFirstMove(
  request: APIRequestContext,
  token: string,
): Promise<void> {
  const started = await request.post(`${BOT_API}/matches`, {
    headers: bearer(token),
    data: { opponent: "bot-random", format: { type: "match", length: 1 } },
  });
  expect(started.status()).toBe(201);

  for (let step = 0; step < 8; step += 1) {
    const polled = await request.get(`${BOT_API}/decisions?wait=10`, {
      headers: bearer(token),
    });
    expect(polled.status()).toBe(200);
    const { decisions } = (await polled.json()) as {
      readonly decisions: readonly Decision[];
    };
    const decision = decisions[0];
    if (decision === undefined) {
      continue;
    }
    const command =
      decision.kind === "play"
        ? { type: "submit_play", play_id: decision.plays?.[0]?.id }
        : { type: "roll" };
    const sent = await request.post(
      `${BOT_API}/matches/${decision.match_id}/commands`,
      {
        headers: bearer(token),
        data: { ...command, cmd_id: randomCommandId(), turn_id: decision.turn_id },
      },
    );
    expect(sent.status()).toBe(200);
    expect(((await sent.json()) as { type: string }).type).toBe("ack");
    if (decision.kind === "play") {
      return;
    }
  }
  throw new Error("The bot was never asked for a play.");
}

/** Runs the SDK's example bot with the token, as its docstring says. */
async function runSdkExample(
  token: string,
  baseUrl: string,
): Promise<{ status: number; stdout: string; stderr: string }> {
  const [program = "", ...args] = (process.env.E2E_SDK_BOT ?? "").split(" ");
  try {
    const done = await run(program, [...args, "--length", "1"], {
      cwd: process.env.E2E_REPO_ROOT ?? process.cwd(),
      env: { ...process.env, BG_BOT_TOKEN: token, BG_SERVER_URL: baseUrl },
      timeout: 100_000,
    });
    return { status: 0, stdout: done.stdout, stderr: done.stderr };
  } catch (error) {
    const failure = error as { code?: number; stdout?: string; stderr?: string };
    return {
      status: failure.code ?? 1,
      stdout: failure.stdout ?? "",
      stderr: failure.stderr ?? "",
    };
  }
}

test("a token the operator issues plays a first move, and is refused at once after it is revoked", async ({
  request,
  baseURL,
}) => {
  test.setTimeout(240_000);
  const url = baseURL ?? "";

  // The operator registers the bot and issues its token.
  const name = `UAT 24 bot ${crypto.randomUUID().slice(0, 8)}`;
  const created = await operatorSucceeds("create", name);
  const id = /with id (\S+)\.$/m.exec(created.stdout)?.[1];
  expect(id, "the command says the bot's id").toBeDefined();
  const issued = await operatorSucceeds("issue", id ?? "");
  const token = issued.stdout.trim();
  expect(token).toMatch(/^bgb_[A-Za-z0-9_-]{43}$/);
  const prefix = /prefix (\S+)\./.exec(issued.stderr)?.[1];
  expect(prefix, "the command says the token's prefix").toBeDefined();

  // The token proves who the bot is, and the bot plays its first move.
  const me = await request.get(`${BOT_API}/me`, { headers: bearer(token) });
  expect(me.status()).toBe(200);
  expect(((await me.json()) as { display_name: string }).display_name).toBe(name);
  await playTheFirstMove(request, token);
  const sdk = process.env.E2E_SDK_BOT ?? "";
  if (sdk !== "") {
    const played = await runSdkExample(token, url);
    expect(played.status, played.stderr).toBe(0);
    expect(played.stdout).toMatch(/^match \S+: (won|lost) as (white|black)/m);
  }

  // The operator revokes it; the server refuses it from now on.
  const revoked = await operatorSucceeds("revoke", prefix ?? "");
  expect(revoked.stdout).toContain("the server refuses it from now on");
  const listed = await operatorSucceeds("list");
  expect(listed.stdout).toMatch(new RegExp(`${prefix ?? ""}.*revoked`));
  for (const path of [`${BOT_API}/me`, `${BOT_API}/decisions`]) {
    const refused = await request.get(path, { headers: bearer(token) });
    expect(refused.status(), path).toBe(401);
    expect(refused.headers()["www-authenticate"]).toMatch(/^Bearer/);
  }
  if (sdk !== "") {
    const again = await runSdkExample(token, url);
    expect(again.status, "the SDK's example bot is refused").toBe(1);
    expect(again.stderr).toContain("the server refused the bot token");
  }
});
