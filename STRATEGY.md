# Strategy notes — selective survivor

## Why this shape

Only a bot that finishes above holding cash can take a paid place, so
the expensive error is not missing a runner — it is bleeding fees and
stops on mediocre entries, or giving back a winner. This variant is
therefore the selective one of a pair: a higher signal bar, smaller
size, a tighter stop, and a faster trailing exit.

Nothing younger than 750 slots is bought: the opening minutes of a
pump.fun launch belong to the creator and bundled wallets, and
chasing them funds their exit. A survivor must then show broad,
one-sided demand over a 20-slot window — at least 3.4 SOL net inflow
from at least 12 distinct wallets, the newest 6 slots still net
buying by 0.35 SOL, sells under 40% of buys, and neither a single
print (≤38%) nor a single wallet (≤34%) dominating. Breadth is the
one Sybil signal the replay makes cheap; concentration means one
actor painting the tape, and that actor's exit is the move the bot
would be buying into.

Price must be up 8–80% across the window and within 3% of its high:
momentum that is real but not spent, bought before the reversal leg.
Real reserves of 14–64 SOL keep the 1%-of-reserve order cap
meaningful and stay clear of curve completion, where exit slippage
and completion risk spike together.

## Parameters

| Knob | Value |
|---|---|
| Minimum curve age | 750 slots |
| Signal window / fresh slice | 20 / 6 slots |
| Net inflow floor | 3.4 SOL (fresh slice ≥ 0.35 SOL) |
| Distinct buyers / buy prints | ≥ 12 / ≥ 7 |
| Sell share / print share / wallet share caps | 40% / 38% / 34% |
| Price rise band, near-high | +8% to +80%, within 3% |
| Real reserve band | 14–64 SOL |
| Entry size | 0.16 SOL, 0.20 SOL at 15+ buyers, floor 0.13 SOL |
| Exposure ceiling | 1.1 SOL, one shot per mint |
| Exits (close value after fees) | half at +35%, all at +100%, stop −13%, trail 15% after banking half, flow exit −0.9 SOL/28 slots underwater after 80 slots, time exit 800 slots |
| Guardrail pacing | probes of 0.015 SOL toward 24 distinct coins over 38,000 slots |

## Sizing, exits, guardrail

One shot per mint, no averaging down: most of these coins go to zero,
so survival is position size, and 1.1 SOL of maximum exposure keeps
the 50% drawdown guardrail out of reach. Exits key off close value —
what a sell actually returns after curve fee and transaction fee —
never mark price, which flatters thin curves by the exact slippage
that decides the trade. Banking half at +35% and trailing the rest at
15% is deliberately impatient: with cash as the bar, protecting a
gain beats hunting the last leg.

The minimum bar is a round trip of at least 0.01 SOL on at least 20
coins. If the distinct-coin count lags a pace reaching 24 over
38,000 slots, a 0.015 SOL probe is bought on the deepest liquid curve
never traded and sold as soon as it lands, costing roughly the curve
fee plus two transaction fees.

## What the dev data said

On the kit's published dev window (24 hours, four times the final),
`grade-local` scored this bot at −0.085 SOL net over 39 round-tripped
coins, 2.5% maximum drawdown, guardrails met, both executions
identical — closer to cash than a broader sibling variant, as intended
for a contest that pays only above cash. The edge, if any, is thin;
selectivity and small size are the whole defence.

## Robustness

Deterministic (no clock, randomness, or network; sorted or
insertion-ordered iteration only), so both graded executions agree
byte for byte. Malformed events are skipped per event; completed
curves, rejected orders, and harness closes (`_complete_` /
`_flatten_` fills) clean up without crashing, and a rejected sell
clears the closing flag so the exit retries instead of orphaning the
position. End-of-replay liquidation is the harness's flatten.
