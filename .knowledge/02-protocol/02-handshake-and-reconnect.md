# Handshake and Reconnect

A player's connection to a match is a WebSocket on `/ws/matches/{id}` (ADR-005, in `.knowledge/artifacts/architecture/`). This page follows one: the `hello` that opens it, how a client catches up, how it applies events, how it sends commands and reads the answers, and what happens after a drop. The [message reference](03-message-reference.md) gives every field; the [overview](01-overview.md) explains the ids. The server's side (authentication by cookie, the Origin allowlist, close codes, the replay limit) is BG-24's, which completes this page.

## Opening a connection

The client connects with its session cookie and sends `hello`: the protocol version it speaks and the `seq` of the last event it applied, 0 for none. The server answers in order:

1. the events after `last_seq`, as `event` messages, when there are 200 or fewer; otherwise a `snapshot` of the whole match;
2. `presence`, which seats are connected;
3. `decision_required`, if this connection's seat must act now.

From then on the server sends each new event of the match as it is committed, and a decision whenever this seat must act.

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server
    C->>S: connect to /ws/matches/{id}, with the session cookie
    C->>S: hello (protocol_version 1, last_seq 7)
    alt 200 events or fewer were missed
        S-->>C: event (seq 8), event (seq 9), ...
    else more were missed
        S-->>C: snapshot (seq 412)
    end
    S-->>C: presence (white online, black online)
    S-->>C: decision_required (turn_id, kind, actions, graph)
    C->>S: submit_play (cmd_id, turn_id, play_id)
    S-->>C: ack (cmd_id, duplicate false)
    S-->>C: event (play_made, seq 10)
```

A `hello` that names a version the server does not speak gets an `error` with `UNSUPPORTED_PROTOCOL_VERSION` and no command id. `hello` keeps its shape in every version, so the refusal is always readable.

## Applying events in order

Every event carries its `seq`, its gap-free position in the match's log, and `state`, the match after it. A client keeps the `seq` of the last event it applied and, for each `event` message:

- **the next one** (`seq` is the last one plus 1): it replaces its view with `state`, plays the event (animation, sound, move list) and records `seq`;
- **one it has applied** (`seq` is not above the last one): it ignores it, since a replay may repeat what a client already has;
- **one after a gap** (`seq` is more than one above): it missed events; it reconnects, or sends `hello` again, with the last `seq` it applied.

A `snapshot` replaces everything: the client takes its `state` and its `seq`. Because every event carries the state after it, a client never applies an event itself, and the view it shows is always one the server sent.

## Sending commands

A game command carries two ids:

- **`cmd_id`**, a UUIDv7 the client creates before the first send. When the connection drops before the answer arrives, the client sends the command again after reconnecting, with the same `cmd_id`.
- **`turn_id`**, the `turn_id` of the `decision_required` the command answers.

The server answers every command with exactly one message carrying its `cmd_id`:

| Answer | When |
|---|---|
| `ack`, `duplicate: false` | The command was applied; its events follow as `event` messages |
| `ack`, `duplicate: true` | The command had been applied already, under the same `cmd_id`; nothing changes, and the client may forget it |
| `error`, `STALE_TURN` | Its `turn_id` is not the current decision's: the client acted on a decision that has passed, such as a double clicked just as the opponent's turn began |
| `error` with another code | The command was refused for another reason: see the codes in the [message reference](03-message-reference.md) |
| `error`, `INVALID_MESSAGE` | The frame was not a valid client message; the error carries the frame's `cmd_id` when it had a valid one, and `null` otherwise |

A client keeps each command it sent until its answer arrives. After a reconnect it re-sends the ones still unanswered: those the server applied come back as duplicates, and the others are applied once.

## Decisions

`decision_required` goes only to the side that must act, and names that side, since one client holds both sides in hot-seat. Its `kind` says what the side must decide, `actions` lists the command types it may send now (and nothing else is accepted), and a play decision carries the legal-move graph of the roll. The client walks the graph, one edge per checker move, and submits the play id of the leaf it reaches with `submit_play`.

A decision stays pending until the side acts: after a reconnect, the server sends it again, with the same `turn_id`.

## Turn ids

The server chooses turn ids; the convention, which the fixtures follow, is the `seq` of the last event when the decision was issued. Every committed command appends at least one event, so the number changes with every decision and never repeats, and a command that answers an older decision is stale.
