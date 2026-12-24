# Game Domain

## 01-engine-vocabulary.md - Engine Vocabulary
The rules engine's value objects (sides, dice, checker moves, plays, the board, the cube, variants, match settings and state), how the board counts checkers in each side's own pip numbers, and the invariants every value enforces.

## 02-move-rules.md - Move Rules
Which checker moves and plays the rules allow, each rule with the golden positions that pin it down, and how the reference generator, its canonical plays and GNU Backgammon's position key work.

## 03-fast-move-generation.md - Fast Move Generation
How the fast generator finds exactly the reference generator's plays about twelve times faster, how it is checked against it, and how to run and read the move-generation benchmark, with its recorded baseline.
