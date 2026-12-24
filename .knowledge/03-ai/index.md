# AI Players

## 01-agent-contracts.md - Agent Contracts
The AI package's two contracts, a synchronous `Policy` and an asynchronous `Agent`, the decision vocabulary they share and how it maps onto the match decider, the rule by which policy bots answer resignation offers, and the random bot.

## 02-process-pool.md - Process Pool
How `PolicyAgent` runs a policy in spawned worker processes within a deadline, how every failure ends in the fallback's decision, how the pool recovers from crashed and stuck workers, how to wire it, and how it is tested with real workers.

## 03-bot-ladder.md - Bot Ladder
The bots to come, from the random bot to the TD-Gammon network and the Claude opponent: what each adds, how it plugs into the contracts, and how bots are measured.
