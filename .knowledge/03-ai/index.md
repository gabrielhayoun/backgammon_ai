# AI Players

## 01-agent-contracts.md - Agent Contracts
The AI package's two contracts, a synchronous `Policy` and an asynchronous `Agent`, the decision vocabulary they share and how it maps onto the match decider, the rule by which policy bots answer resignation offers, and the random bot.

## 02-process-pool.md - Process Pool
How `PolicyAgent` runs a policy in spawned worker processes within a deadline, how every failure ends in the fallback's decision, how the pool recovers from crashed and stuck workers, how to wire it, and how it is tested with real workers.

## 03-bot-ladder.md - Bot Ladder
The bots to come, from the random bot to the TD-Gammon network and the Claude opponent: what each adds, how it plugs into the contracts, how bots are measured, and the TD bots on the ladder (BG-56): their decision times, every rung's points per game against PubEval, and the neighbouring rungs' measurements.

## 04-arena.md - Arena
The `backgammon-arena` command that measures every bot: single money games without the cube between two registered bots by default, or money games and matches to n points with the doubling cube, seeded and reproducible, in duplicate pairs when asked; wins and points per game or per match with their 95% intervals; the round-robin of several bots over worker processes with its JSON log; the registry where bots are added; playing a bot yourself in the terminal; and where its time goes.

## 05-heuristic.md - Heuristic Bot
The first real bot and every agent's fallback: its hand-written evaluation in pips (race, blots and their shots, points, primes, back checkers, the bar, the bear-off), how it picks a play and breaks ties, how its weights were checked, the baseline cube rule it shares with PubEval, its speed and its strength against Random.

## 06-pubeval.md - PubEval
Gerald Tesauro's published benchmark evaluation (1993) and the bot that plays by it: where its weights come from, how a position becomes 122 inputs, race or contact, how a play is chosen, how the code is checked against the compiled reference, its cube baseline, and its speed and strength in the arena.

## 07-claude.md - Claude Opponent
The agent that asks Claude for each play behind the optional `llm` extra (shared with the ChatGPT player since BG-82): one structured call per real choice with a cached system prompt, its settings and variables, every case in which the heuristic bot plays instead, availability and the cost controls of a guests-only product, the per-call records, and how it is tested without a network.

## 08-search.md - n-ply Search
The search rung of the ladder: the evaluator contract and its scale, a cubeless equity for the side on roll; how the heuristic's one-sided score became a calibrated two-sided equity, and why PubEval's scores cannot be searched; expectiminimax over the 21 rolls with its top-k filter; the fast search the bots play with (a chance node's positions in one batch, a transposition table, a time budget) and its benchmark; the search bots, their speed, the gate where 1-ply beats 0-ply, and the same search on the TD champion (BG-56): its rows in the benchmark, the batching gain and the server defaults.

## 09-td-network.md - TD Network
What the bots need to use the TD-Gammon network: Tesauro's 196 inputs from the side on roll, the 196-80-5 network and its float64 forward pass, the five outputs with their clamp and the cubeless equity they give, the model files (`weights.npz` and a versioned, strictly read `manifest.json`), the `TDEvaluator` the search plays on, its speed on batches of 300, and what the learner, the gate, the TD bots, the cube strategy and the analysis must know.

## 10-python-bot-sdk.md - Python Bot SDK
The `backgammon_bot` package that lets a Python program play on the platform: a bot in twenty lines, the `Bot` protocol with its defaults, the REST client and its errors, the two transports and the close codes they map, the runner and the rules it keeps (each decision once, one command id for every resend, waiting as the server says, the end of a match), the limits it meets, how the token is kept secret, its tests, and what the MCP server builds on.

## 11-td-training.md - TD Training
The offline learner of the TD rung: the `backgammon-train` command with its run folder, checkpoints that resume exactly and learning curve against PubEval; the TD(λ) update with eligibility traces, the perspective flip and the hand-written backward pass, and the three proofs of them (finite differences, a worked game, an independent learner); greedy self-play on the engine; rounds of games and worker processes; the speed in games per second and what a campaign will cost; a 2,000-game run; and what the gate and the campaign (BG-55) must know.

## 12-td-champion.md - TD Champion
The gate and the first champion of the TD rung: `backgammon-gate`, which plays a candidate against the champion (PubEval for the first) over 10,000 duplicate-dice games at 0 plies and passes it only if the lower end of its points-per-game interval is above zero; the gating report; `backgammon-promote`, which copies a candidate into `models/champion/` only on a report that passed, belongs to it, played 10,000 games and is the newest, with a message for each refusal; manifest format 2 that carries the gate's summary; the first champion (300,000 games, +0.387 points a game against PubEval, interval +0.361 to +0.412) with its curve, its exact command lines and how to reproduce its gate; and how the TD bots of the ladder (BG-56) muse it know.

## 13-mcp-server.md - MCP Server
The `backgammon_mcp` package (`sdk/mcp`, BG-61 and BG-62) that lets an LLM client such as Claude Code play a match through MCP tools: how to run it and the owner's command to register it, the four reading tools and eight acting tools with their arguments (`start_match` among them), how a model finds a game with no lobby, a sample session, the resource `backgammon://rules`, what a model sees (the bot's own seat and numbering, numbered legal plays and their notation), the rules the server keeps (a model answers the decision it was shown, a command with no answer is sent again with the same id, a limit is told and not waited out, the wait is the long-poll in slices), how the token and standard output are kept clean, the package's layers and pinned MCP SDK, its tests over fakes, sessions and the real platform, the acceptance test (the real server as a process over PostgreSQL, driven over stdio), and the owner's runbook for the Claude Code run (UAT-22, pending the owner's run).

## 14-cube-strategy.md - Cube Strategy
The `CubeStrategy` port of the TD bots (BG-58): the cube's situation and the network's chances in, a double or a take out; Janowski's model with a cube-life index of 0.68 for money games, with gammons, the Jacoby rule and the maximum; match-winning chances from the Kazaross-XG2 match equity table (its source, its licence and the one typo corrected) for matches, with the Crawford and post-Crawford games, free drops, the dead cube and long matches; the bounds on the network's gammon chances; how a bot is given a strategy (`CubePlayer`) and the arena's `-baseline` bots; the strategy measured against the baseline rule in duplicate-dice matches and money games; the tests; and what BG-59 must know.

## 15-ratings.md - Ratings
The FIBS ratings of the built-in bots (BG-59, ADR-011): the formula with the match length, the stake and the newcomer ramp counted in match points; the update in the order the round-robin played the matches; the `backgammon-arena ratings` command that rates a round-robin's JSON log and measures each bot's points per game against PubEval; the versioned ratings report, its history and its strict reader; the first committed report from a round-robin of the ladder, with its commands, sizes, durations and how stable it is; how the bots' own limits show in a rating (a bot that never wins, the order, the run's length); and what the catalogue and the leaderboard (BG-63, BG-71) must know.

## 16-llm-players.md - LLM Players
The ChatGPT player beside Claude and one arena bot for each LLM model (BG-82), and the two ChatGPT bots of the server's catalogue (BG-84), under the same switch, daily cap and records as Claude's: which models and why, the Responses API call, the price table, the recording of every game as gzipped JSON Lines and its replay with the engine, the spend guard with its daily cap, the commands, what a recorded game cost, and how it is tested without a network or a key.

## 17-llm-tournament.md - LLM Tournament
The recorded tournament of the Claude models and the TD-Gammon network, and the report that compares them (BG-83): the format (single money games without the cube, in duplicate pairs), the field and the size of each pairing, what each model cost and how long it took, points per game with their intervals, head-to-head records, FIBS ratings, the move quality of every play against the TD champion's judgement (equity lost, blunders, plays equal to the judge's, fallbacks), annotated examples of a model's comment beside its mistake, which model is better and how sure we are, the caveats, the state of the GPT models (pending OpenAI credit), and the exact commands to reproduce or extend the run.

## 18-llm-strategy.md - LLM Strategy
Does strategy knowledge read through retrieval help the Claude models play better against TD-Gammon (BG-86)? The question, a verified reading list of the best-regarded backgammon books, the original corpus of strategy notes and its BM25 retriever, the three modes (`none`, `rag`, `primer`), the recorded experiment on the same dice as the tournament's baseline, the results beside it (points per game, equity lost per play, blunders, the hit bias, cost and latency), what the numbers say, the caveats, and the commands to reproduce it.

## 19-td-variants.md - TD Variants
Models that differ from the champion in one stated way (BG-87, ADR-019): the `expert-v1` encoding with its 33 hand-crafted inputs, each defined in a table, and how shots and escapes are counted by the rules and checked against the engine; networks of other sizes and with a second hidden layer; the five names (`td-raw-80` to `td-expert-deep`) and their arena bots; the speed of each shape and the smoke trainings that show they learn; how to train, gate and promote a variant; and what BG-88's full campaign did, in short.

## 20-td-variants-results.md - TD Variants Results
The campaign BG-88 ran on the variants: four networks trained for 300,000 games each with the champion's recipe, their learning curves against PubEval, 10,000-game gates against PubEval and the champion and head to head, which change helped (the hand-crafted inputs, by about +0.11 points a game; width and a second layer did not), decision time at 0 and 1 ply, a round-robin and FIBS ratings, the variants added to the server's catalogue, the caveats and the commands to reproduce it.

## 21-shareable-clips.md - Shareable Clips
Short vertical videos of the most striking recorded games, with the models' comments as captions, for the owner to post (BG-89): the format (1080 by 1920, 60 seconds at most, a title card, the board playing each move, the caption, an end card), the files and where they go, `make clip` and how it works (the engine reads the record, the app's real board in muted Chromium, Pillow, Playwright's recorder), converting WebM to MP4 once ffmpeg is installed, the five candidate stretches with the reason for each and the command that makes it, and what the tool does not do.

## 22-book-rag.md - Book RAG
Retrieval from the owner's own backgammon book, kept on the owner's machine, and a recorded re-run of BG-86's experiment (BG-90): the source (Paul Magriel's *Backgammon*, 1976, named and never quoted), how a scanned PDF becomes a corpus (a pinned one-off OCR tool, its quality measured, the sections), the `--strategy-corpus` option and what a record may and may not hold, the results beside BG-83's baseline and BG-86's notes (no gain from the book, and none over the notes), what the numbers say, the caveats and the commands.

## 23-llm-with-the-engine.md - LLM with the Engine
What a language model does best beside an engine that plays far better (BG-91): a tournament of the ten network bots in 90,000 money games (TD Expert Deep at 1 ply is best against the field, level with the champion head to head), the three roles handed to Claude (`advice`: the engine's top plays; `examples`: solved positions with the same roll; `explain`: the engine plays and the model says why), the results (with the advice every model plays at the engine's level for a quarter to a fifth of its cost alone; examples do not help), the explanations, the caveats and the commands.

## 24-the-ladder.md - The Ladder
Games won out of 10 against PubEval and the two best networks, by category (BG-92): Claude alone 1.4 to 2.8, with the notes or the book about the same, with TD-Gammon as a tool 4.5 to 7.0 at the engine's level for a quarter of the cost; every move graded by GNU Backgammon (Claude alone 68 thousandths a move, with the tool 6.2, PubEval 30.5), and our best network against GNU Backgammon (4.4 games in 10 at its world-class setting, level with its fast one).

## 25-longer-training.md - Longer Training
TD Expert Deep and TD Expert 80 trained on from 300,000 to 1,000,000 games (BG-93), every snapshot graded by GNU Backgammon on the same positions: small, late gains (TD Expert Deep 6.0 to 5.6 thousandths a move at 1 ply, 2.9 to 2.7 at 2 plies, GNU Backgammon's world-class band), a passed gate against its parent (+0.039 points a game) and the new model `td-expert-deep-1m`; TD Expert 80's gain does not show in games.
