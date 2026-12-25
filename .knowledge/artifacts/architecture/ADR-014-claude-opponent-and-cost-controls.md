# ADR-014: Claude opponent and cost controls

**Status**: Accepted (amended by BG-82, 2026-12-25: see the note at the end)

**Date**: 2026-12-24

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (the AI package's dependencies, and the SDK only through an extra), [ADR-003](ADR-003-legal-move-graph.md) (a bot names its play by its id among the legal plays), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (the `Agent` contract, the fallback that runs on the event loop, and the resignation rule)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-34/spec.md`, `.knowledge/artifacts/tickets/BG-34/plan.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Component 6, Decision 14, Risk 5 and the open question on Claude's cube and resignation decisions)

## Context

The platform offers an in-app Claude opponent (FR-306): a bot that asks Claude, through the Anthropic Messages API, which play to make, and shows a one-line comment with each move. Three requirements bound it:

- **Legal and on time.** Like every bot, it must only make legal plays and never stall a match (FR-303). Claude waits on the network, so it is an `Agent`, not a policy (ADR-012), and a call can go wrong in many ways: a safety classifier can decline it, the answer can stop at the output cap, the call can time out or fail, and the answer can name no legal play.
- **Within budget.** Every call costs money, and the operator pays for every player's (Risk 5).
- **Guests only.** The owner changed the product's scope on 2026-12-24: there is no online play between people and there are no user accounts; everyone is a guest. The plan's guards "registered users only" and "a daily quota per user" therefore cannot exist.

The default model, Claude Opus 5.5, shapes the call: it rejects a forced `tool_choice`; its thinking is always on, its depth set by the effort, whose default (`medium`) differs from other models' (`high`); its safety classifiers can decline benign requests, which a server-side fallback can rescue; and it caches prompt prefixes of at least 512 tokens.

The blueprint also left a question open for this decision: does Claude answer cube and resignation questions too, or does the heuristic bot?

## Decision

1. **One structured call per real play.**
   - A decision with a single legal choice makes no call. A play with a real choice makes exactly one Messages API call.
   - The message numbers the legal plays from 0, in the order of the request's plays, so a number is a play id (ADR-003). Claude answers with a structured output, the JSON object `{play_id, comment}`, which the code reads again and range-checks against the plays.
   - No tool and no forced `tool_choice`: structured outputs are the documented way to get JSON back from Claude Opus 5.5.
2. **The prompt.**
   - A frozen system prompt, the same bytes on every call, sent first with a cache breakpoint: it explains how a position and its plays are written, what to weigh, and what to answer. At about 860 tokens it is above the model's caching minimum.
   - A per-decision message that holds game state only: the game and the score, the cube, both sides' checkers in the mover's numbering, the dice and the numbered plays. No player's text ever reaches it.
   - Claude is asked for a one-line comment for its opponent, which says what the play does, and never for its reasoning.
3. **The settings.**

   | Setting | Value |
   |---|---|
   | Model | `claude-opus-5-5`, changeable with `BG_CLAUDE_MODEL` |
   | Effort | from the difficulty, `BG_CLAUDE_DIFFICULTY`: easy `low`, medium `medium` (the default), hard `high`; always sent |
   | Thinking | adaptive, always requested |
   | Output cap | 8,000 tokens a call, thinking included |
   | Timeout and retry | 60 s per attempt and one retry, both the SDK's |
   | Refusal fallback | server-side, `fallbacks: "default"` under the `server-side-fallback-2026-07-01` beta |
   | Key | `BG_ANTHROPIC_API_KEY`, read only by the code that builds the client; the agent never reads the environment |

4. **Every failure ends in the heuristic bot's move.** The agent's fallback policy, the heuristic bot, plays when the call is refused (after the server-side fallback), stops at the output cap or for any other incomplete reason, answers something that is not the JSON object, names no legal play, times out after its retry, or fails in any other way. The agent logs the reason, never the prompt, the answer or the key.
5. **Cube and resignations are not asked.** Claude is asked only for plays. Before rolling and when doubled, the agent answers with the heuristic bot's baseline cube rule; a resignation offer is answered by the rule every policy bot shares (ADR-012). Claude never doubles and never offers to resign.
6. **Cost controls for a guests-only product.**
   - **Built with the agent (M2):** without an API key, or with the kill switch `BG_CLAUDE_KILL_SWITCH` on, the agent reports itself unavailable, so the product can hide it, and plays its fallback's move if asked anyway; availability is read at every decision. Each call's output is capped. Forced moves, cube decisions and resignation answers cost nothing. Every call yields a small record, with the model that answered, the effort, the tokens of every attempt and its outcome, which the caller receives.
   - **Built by the product (M5):** the operator's global budget, a daily cap on calls or tokens across all guests, fed by the records, replaces per-user quotas; when it is spent, the product hides the bot and running games fall back. Optionally, a per-guest-session rate limit spreads the budget. A live kill switch, flipped without a restart, uses the same availability check.
7. **Boundaries.**
   - The Anthropic SDK comes with the `[llm]` extra of `backgammon-ai`, never as a hard dependency.
   - Inside `backgammon_ai.llm`, only the SDK adapter imports the SDK: the agent depends on a port, `ClaudeClient`, which the adapter implements and the tests fake.
   - Only the arena's registry imports `backgammon_ai.llm`, and only when it builds the `claude` bot; the server's composition root joins it in M5. Import-linter contracts enforce both.

A play with a real choice:

```mermaid
sequenceDiagram
    participant S as Seat (arena or MatchSession)
    participant A as ClaudeAgent
    participant C as ClaudeClient (SDK adapter)
    participant M as Messages API
    participant H as Heuristic bot

    S->>A: decide(request)
    A->>C: ask(cached instructions, decision, effort, schema)
    C->>M: one call, with the server-side refusal fallback
    M-->>C: answer, or an error after one retry
    C-->>A: reply: stop reason, text, model, tokens
    alt a complete answer that names a legal play
        A-->>S: Claude's play, and a record with its comment
    else refused, cut off, invalid, out of range, timed out or failed
        A->>H: policy_decision(request)
        H-->>A: decision
        A-->>S: the heuristic bot's play, and a record with the reason
    end
```

## Rationale

- **Numbers, not notation.** The server already knows every legal play (ADR-003). Asking Claude for a number among them leaves nothing to parse and nothing illegal to submit; a range check catches the rest. Structured outputs guarantee the shape on the API's side, and the code still checks it, because a refused or cut-off answer may not follow it.
- **A cached, frozen system prompt.** Everything that never changes is sent once per five minutes at most, and a game's decisions, seconds apart, read it from the cache. The decision follows the breakpoint; a top-level automatic breakpoint would land after the unique message and pay a cache write for nothing.
- **An explicit effort.** It is Claude Opus 5.5's main control of thinking, cost and latency. Sending it on every call, the default too, keeps the bot's strength the same if the model changes. `hard` stops at `high`: `xhigh` and `max` think much longer than the 60 s timeout allows.
- **The default fallback mode.** It routes a declined request by its category to the model Anthropic recommends, with no model name to migrate when one retires; a model without fallbacks simply runs alone.
- **The SDK's timeout and retry.** It retries what is worth retrying (timeouts, connection errors, 408, 409, 429 and server errors) with its own backoff; nothing is reimplemented.
- **The heuristic bot as the one fallback.** It is legal by construction, deterministic and fast enough to run on the event loop (BG-32), so every failure is cheap to absorb and the game goes on.
- **Plays only.** A double may be offered at the start of almost every turn: asking Claude would double the calls and the waiting for a decision rarely taken, and its cube judgment cannot be measured in the arena, which plays without the cube. The baseline rule is free, consistent and never absurd at a match score; the resignation rule never accepts less than the bot could still win. Plays are where the comment matters to the person playing.
- **A global budget for guests.** Without accounts there is no user to count a quota for; a global cap bounds the whole bill whatever the number of guests, and a per-session limit keeps one guest from spending it all. The per-call records carry exactly what a budget counts: calls and tokens, refused attempts included.
- **A port in front of the SDK.** The agent's logic is tested with in-memory clients; the adapter is tested on the real SDK with a fake transport; no test touches the network, and an SDK change stays in one module.
- **Alternatives considered:**
  - *Tool use with a forced `tool_choice`* (blueprint option A): a 400 on Claude Opus 5.5, and a tool that exists only to return JSON is what structured outputs replace.
  - *Free-text moves parsed from notation* (option C): fragile, ambiguous for joined moves, and it would put rules in the parser.
  - *An `enum` of the legal ids in the schema*: a new schema for each number of plays, each compiled on first use; a range check does the same in code.
  - *Asking Claude for cube and resignation decisions with a second structured output*: more calls and latency for decisions rarely taken, which no test can measure yet.
  - *Per-user quotas and "registered users only"*: impossible in a guests-only product.
  - *An agent-level deadline on top of the SDK's timeout*: the arena has no deadline and the server's seat deadline arrives with M5's wiring.
  - *The SDK's client-side refusal middleware*: meant for platforms without the server-side fallback; the Claude API has it.

## Consequences

### Positive

- Every decision is legal and arrives, whatever Claude, the network or the SDK does: the worst case is the heuristic bot's move.
- Spend is bounded per call by the output cap, stopped by the kill switch or a missing key, never incurred for forced moves, cube decisions or resignation answers, and measured per call for M5's budget.
- The system prompt is cached across a game's decisions.
- The bot runs in the arena today with a fake client, and with a real key when the owner chooses: `backgammon-arena claude heuristic`.
- Without the extra, the AI package, the arena and the server run as before.

### Negative

- A call waits up to 60 s per attempt, with one retry: about two minutes, plus the SDK's backoff, before the fallback plays. M5 sets the seat's deadline from measured latencies.
- Claude's own cube judgment is unused; the heuristic bot's baseline rule plays the cube for it, with its money-play margins.
- A declined or cut-off call can still cost tokens; the records count them, and the budget must too.
- The SDK is held below 2.20, and its dependency jiter below 0.20, until their newest releases are two weeks old: Dependabot widens the bounds.
- In M2 the kill switch is an environment variable, read at start-up: turning it on needs a restart until M5 makes it live.

### Neutral

- The model that answered may be a fallback model, named in each record, and priced as that model.
- The arena refuses to seat an unavailable `claude` (exit status 2, naming the variable to set) instead of letting the heuristic bot play under its name.
- When the TD network and its cube strategy arrive (M4), the agent's fallback, and so its cube rule, can change without changing the agent.

## Related Guidelines

**Guidelines (Y###, PY###) - what to follow:**

- **Y103-DEPENDENCY-INJECTION**: the agent receives its client, settings, fallback and record callback; only the composition code reads the environment.
- **Y104-DEPENDENCY-INVERSION**: the agent depends on the `ClaudeClient` port, not on the SDK.
- **Y405-MOCKING**: only the external API is faked, at its boundary.
- **PY102-USE-PROTOCOLS**: `ClaudeClient` is a `Protocol`.
- **PY500-SPECIFIC-EXCEPTIONS** and **PY507-CUSTOM-EXCEPTIONS**: the SDK's typed errors become `ClaudeTimeoutError` and `ClaudeCallError`.

**Anti-patterns (Z###, PZ###) - what to avoid:**

- **PZ113-MIXED-SYNC-ASYNC**: the port and the agent are asynchronous only.
- **Z303-OVER-MOCKING**: in-memory clients and a fake transport, never a mock of the agent's own logic.
- **Z113-SPECULATIVE-GENERALITY**: no budget, quota or live switch before M5 needs them.

## Note of 2026-12-25 (BG-82)

The decisions above stand for a second provider. BG-82 renamed the port and its records provider-neutral (`LlmClient`, `LlmRequest`, `LlmReply`, `LlmCall`, `LlmError`, and `LlmAgent`, whose `ClaudeAgent` and `OpenAIAgent` subclasses only name their provider for the logs), added the ChatGPT client on OpenAI's Responses API with a strict JSON schema, and a price table (`llm/pricing.py`) from which every call's cost is read. The product's budget in M5 is still the operator's, and BG-65 builds it on `cost_usd`; the arena has its own, a cap in US dollars per UTC day (100, standing for the owner's 100 euros a day) that stops a run before a game and before a call. See `.knowledge/03-ai/16-llm-players.md` and `.knowledge/artifacts/tickets/BG-82/`.

## References

- `backend/ai/src/backgammon_ai/llm/` and `.knowledge/03-ai/07-claude.md`
- [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs)
- [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)
- [Effort](https://platform.claude.com/docs/en/build-with-claude/effort)
- [Refusals and fallbacks](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback)
