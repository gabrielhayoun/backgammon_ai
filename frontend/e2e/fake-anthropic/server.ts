import { createServer, type IncomingMessage, type ServerResponse } from "node:http";

// A fake Anthropic Messages API for the stack suite (BG-72): the one place where the
// platform's Claude bots call out. The app's Anthropic SDK reaches it through the SDK's own
// base-URL variable (`ANTHROPIC_BASE_URL`), and nothing in the server knows that: a fake
// that production code could detect would prove nothing. It answers every
// `POST /v1/messages` with a scripted, valid reply, so a Claude match costs nothing:
//
//   - it chooses a legal play (the first one the request lists, which is always legal) and
//     comments on it in one plain line, "Fake Claude plays <play>, as scripted.";
//   - it reports a small, fixed use of tokens, so a call has a real, tiny cost in the
//     server's records;
//   - on request it reports a heavy use for the next reply, so that one call can spend a
//     day's budget (the budget scenario). `POST /control {"output_tokens": N}` sets the
//     output tokens of the next reply only; `GET /calls` says how many calls came.
//
// It runs from the browser suite's image (`compose.e2e.yaml`, `fake-anthropic`) and on its
// own (`node e2e/fake-anthropic/server.ts`, Node 24 strips the types); it has no dependency.
// `FAKE_ANTHROPIC_PORT` (8272 by default) and `FAKE_ANTHROPIC_HOST` (`127.0.0.1`) say where.
// No real key is ever needed, and none is read.

const PORT = Number(process.env.FAKE_ANTHROPIC_PORT ?? "8272");
const HOST = process.env.FAKE_ANTHROPIC_HOST ?? "127.0.0.1";

interface Usage {
  input_tokens: number;
  output_tokens: number;
  cache_creation_input_tokens: number;
  cache_read_input_tokens: number;
}

/** The tokens of an ordinary scripted reply: the instructions read from the cache. */
const ORDINARY: Readonly<Usage> = {
  input_tokens: 420,
  output_tokens: 60,
  cache_creation_input_tokens: 0,
  cache_read_input_tokens: 860,
};

/** The most a request body may weigh: a decision is a few kilobytes. */
const MAX_BODY = 1_000_000;

let calls = 0;
/** The output tokens the next reply reports instead of the ordinary ones, once. */
let heavyOutputTokens: number | null = null;

/**
 * Reads the plays a request lists, as the platform's prompt writes them: after the line
 * `Legal plays:`, one `<number>: <play>` line each.
 */
function legalPlays(message: string): readonly string[] {
  const lines = message.split("\n");
  const start = lines.findIndex((line) => line.trim() === "Legal plays:");
  if (start < 0) {
    return [];
  }
  const plays: string[] = [];
  for (const line of lines.slice(start + 1)) {
    const play = /^(\d+): (.*)$/.exec(line);
    if (play === null) {
      break;
    }
    plays[Number(play[1])] = play[2] ?? "";
  }
  return plays;
}

/** The text of the request's one user message. */
function userMessage(body: unknown): string {
  if (typeof body !== "object" || body === null || !("messages" in body)) {
    return "";
  }
  const messages: unknown = body.messages;
  if (!Array.isArray(messages)) {
    return "";
  }
  const [first] = messages as readonly unknown[];
  if (typeof first !== "object" || first === null || !("content" in first)) {
    return "";
  }
  return typeof first.content === "string" ? first.content : "";
}

/** The model a request asks for, which the reply names. */
function askedModel(body: unknown): string {
  return typeof body === "object" &&
    body !== null &&
    "model" in body &&
    typeof body.model === "string"
    ? body.model
    : "claude-haiku-5-5";
}

/** A Messages API message that carries the scripted answer. */
function reply(body: unknown): Record<string, unknown> {
  const plays = legalPlays(userMessage(body));
  const play = plays[0] ?? "";
  const answer = JSON.stringify({
    play_id: 0,
    comment: `Fake Claude plays ${play}, as scripted.`,
  });
  const usage: Usage = { ...ORDINARY };
  if (heavyOutputTokens !== null) {
    usage.output_tokens = heavyOutputTokens;
    heavyOutputTokens = null;
  }
  return {
    id: `msg_fake_${String(calls)}`,
    type: "message",
    role: "assistant",
    model: askedModel(body),
    content: [{ type: "text", text: answer }],
    stop_reason: "end_turn",
    stop_sequence: null,
    stop_details: null,
    usage,
  };
}

function send(response: ServerResponse, status: number, body: unknown): void {
  const text = JSON.stringify(body);
  response.writeHead(status, {
    "content-type": "application/json",
    "content-length": Buffer.byteLength(text),
  });
  response.end(text);
}

async function readBody(request: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of request) {
    const piece = chunk as Buffer;
    size += piece.length;
    if (size > MAX_BODY) {
      throw new RangeError("the body is too large");
    }
    chunks.push(piece);
  }
  const text = Buffer.concat(chunks).toString("utf8");
  return text === "" ? {} : (JSON.parse(text) as unknown);
}

async function handle(
  request: IncomingMessage,
  response: ServerResponse,
): Promise<void> {
  const path = new URL(request.url ?? "/", "http://fake").pathname;
  if (request.method === "GET" && path === "/health") {
    send(response, 200, { status: "ok" });
  } else if (request.method === "GET" && path === "/calls") {
    send(response, 200, { calls });
  } else if (request.method === "POST" && path === "/control") {
    const body = await readBody(request);
    const tokens =
      typeof body === "object" && body !== null && "output_tokens" in body
        ? body.output_tokens
        : null;
    if (typeof tokens !== "number" || !Number.isInteger(tokens) || tokens < 0) {
      send(response, 422, { error: "output_tokens is a whole number of tokens" });
      return;
    }
    heavyOutputTokens = tokens;
    send(response, 200, { next_reply_output_tokens: tokens });
  } else if (request.method === "POST" && path === "/v1/messages") {
    const body = await readBody(request);
    calls += 1;
    send(response, 200, reply(body));
  } else {
    send(response, 404, { type: "error", error: { type: "not_found_error" } });
  }
}

const server = createServer((request, response) => {
  handle(request, response).catch((error: unknown) => {
    console.error(error);
    send(response, 500, { type: "error", error: { type: "api_error" } });
  });
});

server.listen(PORT, HOST, () => {
  console.log(`The fake Anthropic API answers on http://${HOST}:${String(PORT)}`);
});
