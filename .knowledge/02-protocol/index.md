# Wire Protocol

## 01-overview.md - Overview
What `backgammon_protocol` is and where it sits, the message unions of the match socket and of the Bot API, strict and closed models, ids and sequence numbers, what a client never computes, versions and compatibility, the mappers from engine values, the JSON Schema export, the contract file and the generated TypeScript client, the golden fixtures and how it is all tested.

## 02-handshake-and-reconnect.md - Handshake and Reconnect
How a client opens a match's socket (the cookie, the Origin allowlist and the close codes), says `hello`, catches up by replay or snapshot, applies events in `seq` order, receives its decisions and the presence, sends commands with their `cmd_id` and `turn_id`, what acknowledgements, duplicates, stale turns, unsupported versions and slow connections look like, and how the browser's `WsClient` and `GameSession` follow it.

## 03-message-reference.md - Message Reference
Every client and server message, every match event, the match view, the legal-move graph, decision kinds and their actions, the Bot API's messages and bodies, error codes, the REST bodies and the closed sets of the wire, each with its fields and an example.

## 04-rest-api.md - REST API
The endpoints under `/api/v1` (health, guest sessions, the current user, starting and loading a match, a guest's history, and the Bot API's routes), the session cookie and its attributes, the Bearer token of bots, who may do what, every refusal and its code, the OpenAPI document, the `BG_` settings, and how to run the API locally.

## 05-bot-tokens.md - Bot Tokens and the Operator's Command
How an outside bot gets in without accounts: the token's format and its hashed storage, the `backgammon-bots` commands the operator uses to register bots, to issue, list and revoke their tokens and to set up a match between two bots (locally and in the Compose stack), the verifier the Bot API calls, and how the Bot API and the Python SDK use it.

## 06-bot-api.md - Bot API
How outside AIs play: the Bearer token, the REST long-poll pair with a session in `curl`, a bot's list of its matches and one match in detail, the matches the operator sets up, a bot's decisions with their numbered plays, commands and their answers, the bot socket `/ws/bot` with its close codes and its flow, the abuse limits, the protocol version, and what the SDK and the MCP server build on.
