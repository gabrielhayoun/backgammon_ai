# Wire Protocol

## 01-overview.md - Overview
What `backgammon_protocol` is and where it sits, the two message unions, strict and closed models, ids and sequence numbers, what a client never computes, versions and compatibility, the mappers from engine values, the JSON Schema export, the contract file and the generated TypeScript client, the golden fixtures and how it is all tested.

## 02-handshake-and-reconnect.md - Handshake and Reconnect
How a client connects and says `hello`, catches up by replay or snapshot, applies events in `seq` order, sends commands with their `cmd_id` and `turn_id`, and what acknowledgements, duplicates, stale turns and unsupported versions look like.

## 03-message-reference.md - Message Reference
Every client and server message, every match event, the match view, the legal-move graph, decision kinds and their actions, error codes, the REST bodies of the playable slice and the closed sets of the wire, each with its fields and an example.

## 04-rest-api.md - REST API
The endpoints under `/api/v1` (health, guest sessions, the current user, starting and loading a match), the session cookie and its attributes, who may do what, every refusal and its code, the OpenAPI document, the `BG_` settings, and how to run the API locally.
