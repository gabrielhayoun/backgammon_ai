# Game Domain

## 01-engine-vocabulary.md - Engine Vocabulary
The rules engine's value objects (sides, dice, checker moves, plays, the board, the cube, variants, match settings and state), how the board counts checkers in each side's own pip numbers, and the invariants every value enforces.

## 02-move-rules.md - Move Rules
Which checker moves and plays the rules allow, each rule with the golden positions that pin it down, and how the reference generator, its canonical plays and GNU Backgammon's position key work.

## 03-fast-move-generation.md - Fast Move Generation
How the fast generator finds exactly the reference generator's plays about twelve times faster, how it is checked against it, and how to run and read the move-generation benchmark, with its recorded baseline.

## 04-legal-move-graph.md - Legal-Move Graph
The graph of every legal way to play a roll, which the server sends and the interface walks: its nodes, edges, leaves and deterministic ids, how it is built and pruned, how it is checked against a graph built with the reference rules, and the fixtures the frontend tests against.

## 05-match-flow.md - Match Flow
The match decider that turns commands into events and folds events into state: its phases, its transition table and the state diagram generated from it, its commands, events and errors, the rules it applies (opening roll, turns, cube, resignations, scoring, Crawford, money sessions, forfeits), and how a stateful test checks whole matches.

## 06-position-and-match-ids.md - Position and Match IDs
GNU Backgammon's Position ID and Match ID, which the codecs write and read: both layouts with a worked decoding example, how the Match ID maps to the match state and what it cannot hold, the strict decoders' errors, the fixtures that carry Position IDs, and the tests.
