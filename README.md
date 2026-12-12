# Selective Survivor — pump.fun 6h Paper Sprint

[![make.fun · u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3](https://make.fun/badge/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3) [![rank](https://make.fun/badge/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3/shangenb666/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3/rank.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3) [![reward](https://make.fun/badge/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3/shangenb666/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3/reward.svg)](https://make.fun/bounty/u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3?utm_source=github&utm_medium=readme&utm_campaign=u-hamsyh-pump-fun-6h-paper-sprint-sharpest-cfe357b3)

An autonomous paper-trading bot for the six-hour pump.fun replay,
built for a contest where only finishing above holding cash pays. It
says no often: no curve younger than 750 slots is ever bought, and a
survivor still needs at least 3.4 SOL of net inflow over 20 slots
from at least 12 distinct wallets, sells under 40% of buys, no wallet
or single print dominating, price up 8–80% and within 3% of its
window high, and real reserves in a 14–64 SOL band.

Entries are one-shot and small — 0.16 SOL (0.20 SOL at 15+ distinct
buyers), each mint once, total exposure capped at 1.1 SOL of the
10 SOL bankroll. Exits judge close value after fees: half banked at
+35%, everything at +100%, a −13% stop, and a tight 15% trailing stop
on the remainder, because giving back a winner is the expensive error
when cash is the bar. Flow and time exits cut positions whose demand
has left. Small pacing probes (0.015 SOL round trips) keep the
20-distinct-coin guardrail safe without diluting selectivity.

## Layout

- `main.py` — the whole strategy, standard library only
- `vendor/makefun_bot.py` — the kit's Python shim, copied unchanged
- `STRATEGY.md` — design rationale and parameter table
- `LICENSE` — MIT

## Running

The grader runs `python3 -P -s main.py` and speaks
`agent-fun/replay/v2` over stdin/stdout: one `hello`, then a `batch`
per slot answered with one `reply` of orders, then `done`.
Deterministic throughout — no clock, no randomness, no network — so
both graded executions produce identical action logs.
