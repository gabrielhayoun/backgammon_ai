# Move Input

How a guest plays a turn without the client knowing a single rule. The server's legal-move graph (ADR-003, in the Architecture chapter) lists every play; the client walks it, and sends one id.

## Walking the graph

`src/domain/move` is pure TypeScript.

- **`MoveGraph`** is an immutable walk of the roll's graph. The movable checkers are the starts of the current node's edges. A destination is where chained moves of one checker lead (`13/7/6`). Routes to one destination that end in different nodes (a hit on the way, another die to bear off) are offered as a choice. A node with a single edge, or a single reachable leaf, continues by itself: forced moves are announced and never sent before the confirm.
- **The `move-input` reducer** has four states, `idle`, `selected`, `dragging` and `choosing`, and turns presses, drags, Escape, undo and typed notation into steps of the walk. Undo goes back before the guest's last move and the forced moves after it; forced moves at the start of the turn stay. The state belongs to its decision's turn, so a new decision starts fresh.
- **The room sends the reached leaf's play id** only when the play is confirmed. The server then checks it again: a play the graph does not hold is refused.

## Ways to move

| Input | How it works |
|---|---|
| Click, tap, Enter or Space | Pick up the focused point's checker, then put it down on a highlighted place |
| Drag | Pointer Events on the movable points, for mouse, pen and touch (`touch-action: none` on those points only); the checker follows the pointer, and a drop off the board puts it back |
| Typed moves | **Type moves** takes notation in the mover's numbering: `13/7 8/7`, `13/7/6`, `bar/22`, `6/off`, `13/7(2)`, with `*` optional; `13/6` works when it can be played one way only |
| Keyboard | Arrow keys, Home and End move between the points, the bar and the trays, as the board is laid out |

The board only reports presses and drops (`BoardInput`); what they mean is the reducer's. Movable points are named `…, can move`, the selection `…, selected`, and the legal destinations `…, highlighted`, so the same words guide a screen reader and the browser tests.

In hot-seat, the board turns to the side that must decide, so each player sees their home board at the bottom and their own numbering in the points' names and in notation.

## The action bar and the shortcuts

The action bar offers only the actions the decision lists: **Roll the dice**, **Double**, the answers to a double or a resignation, **Start the next game**, and **Resign**, which shows the three levels. For a play it adds the dice left, **Undo**, **Confirm the play** and **Type moves**.

The board is one tab stop. The room's shortcuts work anywhere except in a text field, without Control, Meta or Alt; each button names its key in `aria-keyshortcuts`, and the room lists them under **Keyboard shortcuts**.

| Key | Does |
|---|---|
| Enter or Space | Pick up the focused point's checker, or put it down |
| Escape | Put the checker back, or close the choices |
| R | Roll the dice |
| D | Double |
| U | Undo the last move |
| C | Confirm the play |
| Q | Show the resign levels |
| N | Type moves |

A whole turn, from the play page to the bot's reply, can be played with the keyboard alone, and a browser test does it.

## What the room says

After each applied event the room says in words what the move did, in a live region labelled **Last move**, and lists the events in the **Moves** tab. Sound and motion never carry information alone. The session layer that delivers the events and the decision is the next page.
