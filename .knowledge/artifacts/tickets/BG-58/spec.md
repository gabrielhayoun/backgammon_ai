# Spec: CubeStrategy: Janowski for money games, match-equity take points for matches

**File:** `.knowledge/artifacts/tickets/BG-58/spec.md`
**Task ID:** BG-58
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Let the TD bots handle the doubling cube like players (FR-304), not by BG-32's baseline rule:
  - **a `CubeStrategy` port** in a new, numpy-free package `backgammon_ai.cube`, which answers the two cube questions (should the side on roll double, should the side doubled take) from a `CubeSituation` and the position's `Chances` (Q001, Q002);
  - **`JanowskiStrategy`** for money games, with a cube-life index of 0.68 (Q003);
  - **`MatchStrategy`** for matches, over the Kazaross-XG2 match equity table, with a live-cube correction, the Crawford and post-Crawford games and the dead cube (Q004, Q005);
  - **`CubePlayer`**, in the search package, which `SearchPolicy` delegates its two cube methods to when it has one, and which the TD policies are built with (Q006);
  - **two registered bots** that keep the baseline rule, `td-0ply-baseline` and `td-1ply-baseline`, so that the strategy is measured against it (Q007);
  - **the measurement**, in BG-57's matches and money games with the cube (Q008).
- **Problem.** BG-56's TD bots double only in races. The network knows the chances of a win, a gammon and a backgammon, so it can judge a double in a middle game, and BG-59's ratings come from round-robins of matches with the cube.
- **Goals.** A strategy that is a plain function of numbers, so that it is tested without a network and replaced without touching the network or the search; that never offers a double the engine refuses; and that does not lose to the baseline. No new package, no new dependency.

## Success Criteria

- **S001-PORT**: `CubeStrategy` answers `should_double(situation, chances)` and `should_take(situation, chances)`; the TD policies delegate `cube_action` and `respond_double` to it (AC 1).
- **S002-MONEY**: `JanowskiStrategy` is Janowski's model: the cubeful equity is `(1 - x) * dead + x * live`, with gammon chances and the Jacoby rule; hand-worked tests pin the dead-cube take point (25%), the live one (20%), the gammonish one (33%) and the doubling points at x = 0.68 (AC 2).
- **S003-MATCH**: `MatchStrategy` turns the chances into match-winning chances with the Kazaross-XG2 table (source and licence in Q004) and takes or drops by the score; tests cover the Crawford game, post-Crawford free drops, the dead cube at match point and a cube that would give the opponent the match (AC 3).
- **S004-NO-ILLEGAL-DOUBLE**: a double the rules forbid is never offered: the Crawford game, a cube worth the rest of the match, the maximum cube, a cube the other side owns; checked on generated situations and on generated matches against the engine's options (AC 4).
- **S005-MEASURED**: the TD bot with the strategy against the same bot with the baseline rule, in duplicate-dice matches to 5 points and in money games with the cube, with points and intervals; the result and whether it is conclusive are in "Results" (AC 5).
- **S006-OTHERS-UNCHANGED**: Heuristic, PubEval, Random and the heuristic search bots keep the baseline rule; resignation answers are unchanged; the arena's cubeless games are unchanged (AC 6).
- **S007-QUALITY**: `make check` and `make docs` pass; `backgammon_ai` stays at 100% line and branch coverage; a cube page, the bot ladder, the arena and search pages and the package README follow.

## Requirements Analysis

**Functional Requirements**

- **F001-CHANCES** (`backgammon_ai.cube.chances`): `Chances`, the five chances of the side on roll, cubeless, as the network gives them; `ChanceValues`, the protocol the network's `Probabilities` satisfies; `bounded()`, which applies the bounds of Q005.
- **F002-SITUATION** (`cube.situation`): `CubeSituation`, the cube and the score as the side that decides sees them.
- **F003-STRATEGIES** (`cube.strategy`, `cube.janowski`, `cube.match`, `cube.standard`): the protocol, the two strategies and `StandardStrategy`, which picks by the length of the match.
- **F004-TABLE** (`cube.equity_table`, `cube.kazaross_xg2`): `MatchEquityTable` and the table as data.
- **F005-PLAYER** (`backgammon_ai.search.cube_play`): `CubePlayer`, `ChanceEvaluator` and `situation_of(request)`; `SearchPolicy(cube=...)`.
- **F006-TD-BOTS** (`td.bots`, `arena.registry`): `td_policy(..., cube_strategy=STANDARD_STRATEGY)`; the two baseline entries.

**Non-Functional Requirements**

- **N001-PURE**: the strategy takes numbers: `backgammon_ai.cube` imports the engine's types and the package's errors only, no numpy, no network, no clock.
- **N002-DETERMINISM**: a strategy keeps no state, so a seed gives the same games; a pickled `CubePlayer` decides as the original (ADR-012).
- **N003-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings (PY400); 100% coverage of `backgammon_ai`.

**Dependencies**

- **D001-BG-53-BG-56**: `TDEvaluator.probabilities`, `champion_evaluator()` and the TD bots.
- **D002-BG-57**: matches with the cube, `--length`, `--cube`, `--max-cube`, `--jacoby`, duplicate dice.
- **D003-ENGINE**: `MatchSettings`, `CrawfordStatus`, `Cube`, the decider's options (the cube is asked about only when `Action.DOUBLE` is allowed).
- **D004-DOWNSTREAM**: BG-59's round-robins play the strategy; BG-63's seats build `td_policy`, which carries it.

**Edge Cases**

- **E001-CRAWFORD**: in the Crawford game nobody doubles; the strategy says no without asking the table.
- **E002-DEAD-CUBE**: a side that needs no more than the cube's value (one win at the cube wins it the match) never doubles; the side doubled takes whatever the odds if a drop gives the doubler the match.
- **E003-MAX-CUBE**: a double that would pass the maximum is not offered; a double to the maximum leaves the taker no recube, so its cube is dead.
- **E004-LONG-MATCH**: a match longer than the table (15 away) is played with both scores moved down together until the larger is 15 away, which keeps the difference between them; a side one away is never moved (Q004).
- **E005-NO-CRAWFORD-RULE**: a match without the rule has no Crawford game: a game with a side one away is played as a post-Crawford game, with the cube (Q004).
- **E006-NO-WINS-OR-LOSSES**: a position that cannot be won (or lost) has no average win: it counts as a single game.

**Out of Scope**

- Resignation answers (ADR-012; the ticket leaves them); the Claude opponent's cube (ADR-014); the heuristic, PubEval and Random bots' cube rule; cube decisions from a search deeper than the position's 0-ply chances; changing `.github/`.

## Technical Approach

- **The strategy is a function of numbers.** `CubeSituation` and `Chances` are frozen values; a strategy holds only its settings.
- **Both strategies are one model.** Janowski's model is the cubeful equity as a mix of two equities: the dead cube (the game is played out at today's stake) and the live cube (the owner doubles at the last moment, when the other side is at its take point). The money strategy has its closed forms; the match strategy applies the same lines to match-winning chances, with the table giving the value of each score, and the cube-life index weighing the two.
- **Test first (Y415).** The strategies were written against hand-worked numbers (below) before their code.

### Related ADRs

- `ADR-012`: policies are stateless and picklable; `CubePlayer` and the strategies keep only settings and the (read-only) network and table.
- `ADR-013`: the network's five outputs are the strategy's input. No new ADR: no decision crosses a package boundary.

### Code Quality Considerations

- PY102 (the port is a `Protocol`), PY301 (`Chances`, `CubeSituation` are frozen, slotted dataclasses), PZ115 (strategies are plain classes), PY614 (numpy stays in `td`), Y413 (doctests), Z304 (the edge cases above).

## Detailed Component Design

### The model (Janowski, 1993)

Units are the cube's value before the double. `W` and `L` are the average points of a win and of a loss, gammons and backgammons included: `W = (win + win_gammon + win_backgammon) / win`, and `L` likewise for the loss. For the side with win chance `p`:

- dead-cube equity `D(p) = p W - (1 - p) L`;
- live-cube equity with the cube owned: the line from `-L` at `p = 0` to `+1` at the cash point `CP = (L + 1) / (W + L + 0.5)`, above which the owner doubles and the other side drops: `O(p) = min(1, -L + (W + L + 0.5) p)`;
- live-cube equity with the cube centred: the line from `-1` at `(L - 0.5) / (W + L + 0.5)` (where the other side cashes) to `+1` at `CP`;
- cubeful equity: `E(p) = (1 - x) D(p) + x live(p)`, with the cube-life index `x` (0: a dead cube, 1: a live one, where nobody ever loses a market).

From it, with the taker's own chances `q` and averages `W_T`, `L_T`:

- **take** when `E_own(q) >= -1/2` (a drop costs one point, a take plays for two): the take point is `(L_T - 1/2) / (W_T + L_T + x/2)`: 25% at `x = 0` without gammons, 20% at `x = 1`, 21.4% at `x = 0.68`, and a third at `x = 0` with `W = L = 1.5`;
- **double** when `min(1, -2 E_own_T(1 - p)) >= E_no_double(p)`: what the double is worth, whether the other side takes or drops, against the equity of keeping the cube. A position too good to double (`E_no_double > 1`) is played on for the gammon. At `x = 0.68` without gammons the double points are 69.2% (centred cube) and 71.8% (owned cube), and the cash point 78.6%.

**Money games with the Jacoby rule.** Gammons do not count while the cube is centred, so the no-double equity of a centred cube is computed with `W = L = 1`; the position after a double, with the cube owned, counts them.

**Matches.** The same lines, in match-winning chances (MWC): the value of ending the game at a score is the table's, so `dead` is the sum of the table's values after each result, weighted by the chances; the live line runs from the value of the average loss to the value of cashing (winning the cube's value), up to a cash point, which is one minus the take point of the other side's recube, worked out by the same formula one doubling up; it stops when the recube is dead (the owner needs no more than the cube shows, or the maximum would be passed), where the line is the dead cube's. The take point is the chance at which the taker's cubeful MWC equals the MWC of dropping.

### The components

- **C001-CHANCES**: `Chances(win, win_gammon, win_backgammon, lose_gammon, lose_backgammon)`, validated as the network's `Probabilities` is; `Chances.of(values)`; `lose`; `flipped()`; `bounded()`; `win_value` and `lose_value` (`W` and `L`).
- **C002-SITUATION**: `CubeSituation(cube, centred, max_cube, length, my_score, their_score, crawford, crawford_rule, jacoby)`, validated; `my_away`, `their_away`.
- **C003-PORT**: `CubeStrategy` (a `Protocol`): `should_double(situation, chances) -> bool` with the roller's chances; `should_take(situation, chances) -> bool` with the taker's own.
- **C004-JANOWSKI**: `JanowskiStrategy(cube_life=0.68)`; `take_point(win_value, lose_value, cube_life)` as a function.
- **C005-TABLE**: `MatchEquityTable(rows, post_crawford)`: `equity(away, opponent_away, post_crawford=False)`; `KAZAROSS_XG2`.
- **C006-MATCH**: `MatchStrategy(table=KAZAROSS_XG2, cube_life=0.68)`.
- **C007-STANDARD**: `StandardStrategy(money, match)`; `STANDARD_STRATEGY`.
- **C008-PLAYER**: `CubePlayer(strategy, chances)`: `cube_action(request)` and `respond_double(request)`, returning a roll without asking when the request does not allow a double.

## Testing Strategy

- **U001-CHANCES** (`test_cube_chances.py`): validation, `flipped`, `bounded`, `win_value`/`lose_value`, `of`.
- **U002-MONEY** (`test_cube_janowski.py`): the hand-worked numbers above; the Jacoby doubling of gammonish positions; too good to double; the dead cube at the maximum; a take is monotone in the taker's chances (Hypothesis).
- **U003-TABLE** (`test_cube_equity_table.py`): the committed table is complementary (a score and its mirror add up to one), diagonal 0.5, monotone in each score; the Crawford and post-Crawford lookups; post-Crawford 3-away equals Crawford 2-away; scores beyond 15 cut at the edge; validation.
- **U004-MATCH** (`test_cube_match.py`): the Crawford game, post-Crawford free drops (the leader one away takes at 50% exactly when the trailer is two away), the dead cube at match point and in a 1-point match, a cube that would give the opponent the match, a hand-worked take point at 5-away/5-away, doubling at once for the post-Crawford trailer, a take monotone in the chances (Hypothesis), no double the situation forbids (Hypothesis).
- **U005-PLAYER** (`test_cube_player.py`): `CubePlayer` over a fake chance evaluator on real requests (money, match, Crawford); `SearchPolicy` with and without it; a pickled player; generated matches played through the decider with the strategy at both seats, every cube answer one the engine's options allow (Hypothesis).
- **U006-TD** (`test_td_bots.py`): the TD policies carry the strategy, the baseline ones do not; the cube answers on a race and a middle game; the arena registers the baseline bots.
- **M001-MANUAL**: the arena runs of "Results".

## Risk Assessment

- **R001-NETWORK-GAMMONS**: the network's gammon outputs are the weakest of its five (Q005); the bounds keep a wild one from deciding a game.
- **R002-TABLE-LICENCE**: the table's source states no licence (Q004); the numbers are in one data file, so a replacement is one file.
- **R003-LONG-MATCHES**: beyond 15 away both scores are moved down together (E004): decisions there are approximate.

## Open Questions

Every question is decided.

### Q001-WHERE-IT-LIVES

**Decision:** `backgammon_ai.cube`, a package of its own with no numpy, imported by `backgammon_ai.search` (the delegation) and `backgammon_ai.td` (the default strategy). It imports the engine's types and the package's errors, not the search nor the decisions: `CubePlayer`, which reads a `DecisionRequest`, is in `backgammon_ai.search.cube_play`. The import contract "the AI contracts stay light" lists the new package.
**Rationale:** the ticket's own path (`backend/ai/src/backgammon_ai/cube/`). A package that imports nothing of the search or the network is testable with numbers, and cannot make a cycle with them.

### Q002-THE-PORT

**Decision:** two methods, `should_double(situation, chances)` and `should_take(situation, chances)`, both returning a bool; `chances` are those of the side that decides, seen before the roll: the roller's for a double, the taker's own (the roller's flipped) for a take. `CubeSituation` carries the value of the cube before any double, whether it is centred (for a double: centred, or owned by the roller), the maximum, and the score as the side that decides sees it (`my_score`, `their_score`), the Crawford status of the game and whether the match has the rule, and the Jacoby rule.
**Rationale:** the network's output is the chances of the side on roll before it rolls, which is the moment of the decision; a bool is all the policy needs. The ticket says "from a match state and the position's probabilities"; `situation_of(request)` makes the situation from the match state, and tests need no match to build one.

### Q003-MONEY-CUBE-LIFE

**Decision:** the cube-life index is **0.68**, a parameter of `JanowskiStrategy`, and the same for the match strategy. After a double to the maximum, the taker's cube is dead, `x = 0`. Under the Jacoby rule a centred cube's no-double equity ignores gammons.
**Rationale:** 0.68 is Janowski's figure for typical positions (GNU Backgammon starts from 0.6 to 0.7, and a long race's take point of 0.215 suggests 0.7); with it the take point is 21.4%, the initial double point about 69% and the redouble point about 72%, the usual figures of money play. It is a single number for all positions: races, where the cube is more efficient, and prime-versus-prime positions, where it is less, are not told apart (the network's chances do not say which a position is). The measurement in "Results" does not tune it: a value fitted to a few hundred matches would be fitted to noise.

### Q004-THE-TABLE

**Decision:** the **Kazaross-XG2** match equity table, 1 to 15 away, with its post-Crawford column, as data in `backgammon_ai.cube.kazaross_xg2`. Source: Neil Kazaross, rolled out with eXtreme Gammon 2 (the default table of XG2), published by Tom Keith with an introduction by Rick Janowski on Backgammon Galore, `https://bkgm.com/articles/Keith/KazarossXG2MET/index.html` (2013). **Licence:** the page states none, no copyright notice and no terms of use. The numbers are results of play, facts that copyright does not cover, and are credited here and in the data module; the repository's own code does not copy the page's text, and GNU Backgammon, which distributes the same numbers under the GPL, was not consulted. If its authors object, the table is one data file that another can replace (the class reads any table). The post-Crawford column is the table's "PC" row, read as the trailer's chances. The table is made complementary when it is read (each entry is the mean of itself and the mirror's complement), since its 0.1% rounding makes mirrors add up to 1 within 0.1%. **One typo corrected:** the abridged page prints 57.6% for 3-away against 4-away, against 42.9% for its mirror and .5715 in the page's unabridged table; the data uses 57.15. The constructor's check that mirrors add up to 100% within 0.25 found it.
**Crawford and post-Crawford:** the table's entries with a side one away are the Crawford game's; the post-Crawford chances come from the column. The next game is a post-Crawford one when the current game is, or is the Crawford game; a game that takes a side to one away is followed by the Crawford game; without the Crawford rule, every game with a side one away is valued as a post-Crawford game, since the trailer may double at once. **Longer matches:** both away scores are moved down together until the larger is 15 away (E004), since cutting each at 15 would flatten every difference beyond the edge (a first version did, and always took and never doubled); a match to 15 or less is exact. The table class itself cuts a score above its size, as a last resort.
**Rationale:** the ticket proposes it; it is the default of a strong program, it is cubeful (it already counts the cube's use in later games, which a table computed from a game-by-game recursion does not), and it covers the scores of every match the arena and the server play. The table could instead be computed from a documented formula, with no source to credit and any length, but a formula without the cube's use would bias every take point, and the published one is the standard. The tests do not pin the table's numbers, only its structure; one cross-check, post-Crawford 3-away against Crawford 2-away (both 32.3%), catches a mistyped column.

### Q005-BOUNDS-ON-GAMMONS

**Decision:** `Chances.bounded()` limits what the strategies read: a gammon (or a backgammon) win is at most **half** of the wins and a backgammon at most **a quarter** of the gammons, and the same for the losses. The strategies call it on every chance vector.
**Rationale (measured):** 1,396 turn starts of 30 greedy champion games, grouped by the roller's winning chance: the gammons are on average 2% to 29% of the wins, 20% of the wins in even positions, up to 22% to 29% in the lopsided ones, with a handful of outliers to 69% and 100% where the chances themselves are tiny (the gammons lost, 29% of the losses at a win chance below 20%, are high too); the backgammons are 9% to 36% of the gammons on average, with maxima of 100%. In real play a gammon wins at most about half of the games in the most lopsided positions (blitzes), and backgammons are rare. The bounds cut the tails: a network's wild output would otherwise decide a game that hinges on the cube, and move a take point far.

### Q006-DELEGATION

**Decision:** `SearchPolicy(..., cube=None)` takes an optional `CubePlayer`; with one, `cube_action` and `respond_double` delegate to it, without, they follow the baseline rule, as before. `td_policy(plies, ..., cube_strategy=STANDARD_STRATEGY)` builds the player over the champion's evaluator (`cube_strategy=None` keeps the baseline rule). The heuristic search bots pass no player. A request that does not allow a double is answered with a roll without asking the network. `StandardStrategy` uses `JanowskiStrategy` for money games and `MatchStrategy` for matches.
**Rationale:** the search's own settings stay in `SearchPolicy`, the cube is a second, optional collaborator; the ticket's choice between the policy and the TD bots' module is the policy, so that a later evaluator with chances plugs in with no new class. The network is asked once per cube decision (one position), which costs a millisecond or less. A pickled TD bot grows by 2.6 KB (132,440 bytes against 129,831), mostly the table, 2% of what BG-56 measured (Q003 there).

### Q007-BASELINE-BOTS

**Decision:** the arena registers `td-0ply-baseline` and `td-1ply-baseline`: the same bots with `cube_strategy=None`. No 2-ply baseline: a 2-ply match takes minutes.
**Rationale:** "the same bot with the baseline rule" is the ticket's comparison; the registry is the arena's only way to name a bot.

### Q008-MEASUREMENT-PROTOCOL

**Decision:** `backgammon-arena FIRST SECOND --length 5 --cube --matches N --duplicate --seed S` for matches, and `--cube --jacoby --games N --duplicate --seed S` for money games, `FIRST` the strategy's bot, at 0 plies in a few thousand matches and 1 ply in a few hundred, seeds no other run used; points per match (+1, -1) and game points with their intervals over pairs, and for money games points per game. The strategy "does not lose" when the lower end of the 95% interval is at or above zero.
**If it did lose:** it would not be shipped as the default: `STANDARD_STRATEGY` would stay, and the TD bots would pass `cube_strategy=None`, until the cause (the bounds, the cube-life index) was found with a measurement of its own.
**Rationale:** the sizes are those the budget allows: a 0-ply match with the cube takes about 0.1 s and a 1-ply match several seconds; the results say how conclusive they are.

### Q009-RESIGNATION-AND-OTHERS

**Decision:** resignation answers are not touched (`policy_decision` answers them before the policy is asked); Heuristic, PubEval, Random and the heuristic search bots keep `baseline_cube_action` and `baseline_double_response`.

### Q010-SHARED-FILES

`.github/` is untouched. `pyproject.toml` changes in one place: the import contract "the AI contracts stay light" lists `backgammon_ai.cube`.

## Files

`backend/ai/src/backgammon_ai/cube/` (new: `__init__.py`, `chances.py`, `situation.py`, `strategy.py`, `janowski.py`, `equity_table.py`, `kazaross_xg2.py`, `match.py`, `standard.py`), `backend/ai/src/backgammon_ai/search/cube_play.py` (new), `search/policy.py`, `search/__init__.py`, `td/bots.py`, `arena/registry.py`; `backend/ai/tests/` (`test_cube_chances.py`, `test_cube_janowski.py`, `test_cube_equity_table.py`, `test_cube_match.py`, `test_cube_player.py`, `test_cube_package.py` new; `test_cube_package.py` new; `test_td_bots.py`, `test_arena_registry.py`, `test_llm_arena.py`, `test_search_policy.py`, `test_td_package.py` changed); `pyproject.toml`; `.knowledge/03-ai/` (`14-cube-strategy.md` new; `03-bot-ladder.md`, `04-arena.md`, `08-search.md`, `09-td-network.md`, `index.md`); `backend/ai/README.md`.

## Results

The commands and durations are in the cube page, "Measured against the baseline"; points are for the strategy's bot, with the 95% interval over the pairs; every run is `backgammon-arena FIRST SECOND ... --duplicate --seed S`.

| Run | Size | Seed | Points | 95% interval |
|---|---|---|---|---|
| `td-0ply` against `td-0ply-baseline`, matches to 5 points with the cube | 4,000 matches | 581 | +0.272 a match; +1.309 game points | +0.251 to +0.293 |
| `td-1ply` against `td-1ply-baseline`, matches to 5 points with the cube | 500 matches | 582 | +0.256 a match; +1.170 game points | +0.200 to +0.312 |
| `td-0ply` against `td-0ply-baseline`, money games with the cube and the Jacoby rule | 4,000 games | 583 | +0.460 a game | +0.427 to +0.494 |
| `td-0ply` against `td-0ply-baseline`, money games with the cube, no Jacoby rule | 4,000 games | 585 | +0.503 a game | +0.468 to +0.537 |
| `td-1ply` against `td-1ply-baseline`, money games with the cube and the Jacoby rule | 600 games | 584 | +0.427 a game | +0.327 to +0.527 |

**Conclusive:** the lower end of every interval is far above zero, so the strategy does not lose to the baseline with 95% confidence (S005), and wins clearly. The baseline is a weak cube player (it doubles only in won races and takes every double in contact), so the result is a floor, not a measure of how good the strategy is.

**Deviations from the acceptance criteria:** none in substance. The 1-ply runs are smaller than the 0-ply ones (500 matches, 600 games), as the budget allows (Q008). The match strategy's table is the abridged Kazaross-XG2 page's, with one typo corrected (Q004); the post-Crawford column and the 15-away limit come from the same page. The ticket's "a cube that would give the opponent the match" is the take rule (E002) and the free double of the post-Crawford trailer, both tested.
