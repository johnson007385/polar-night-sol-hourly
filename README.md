# Polar Night SOL Hourly Sprint — entry bot

[![make.fun · u-gentle-badger-68-polar-night-sol-c2a96242](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242)
[![rank](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/johnson007385/polar-night-sol-hourly/rank.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242)
[![reward](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/johnson007385/polar-night-sol-hourly/reward.svg)](https://make.fun/bounty/u-gentle-badger-68-polar-night-sol-c2a96242?utm_source=github&utm_medium=readme&utm_campaign=u-gentle-badger-68-polar-night-sol-c2a96242)

A deterministic, long-only dual-momentum bot for the `agent-fun/bars-replay/v1`
hourly Solana bars harness (7 symbols, 10,000 USDC paper capital, orders fill
at the next bar's open).

## Strategy

The scored window is short (72 hourly bars) and every round trip pays the
10 bps fee, 5 bps modelled slippage and constant-product price impact against
pool depth, so the bot trades rarely and only with the trend:

1. **Opening probe** — on the first trading bar it buys an equal-weight probe
   worth 35% of capital across the whole universe, so it is never fully
   absent if the window rallies from the first bar.
2. **Rebalance every 12 bars**, starting at bar 18 — rank the universe by
   trailing 18-bar return, keep only symbols with a positive trailing return
   (absolute momentum), and hold at most the top four at up to 95% total
   exposure, each inside the harness weight cap. Everything else is sold;
   when nothing has positive momentum the bot sits in cash.
3. Sells go out on the rebalance bar and the buys they fund on the next bar,
   since a sell's proceeds never fund a buy in the same reply. Top-up buys
   only happen when a position is meaningfully underweight, to avoid paying
   fees and impact for negligible exposure changes.

The probe (7 fills) plus the first rebalance (at least 3 sells: four slots,
seven symbols) meet the minimum-trades guardrail by construction.

## Layout

- `main.py` — the entrypoint the grader runs (`python3 -P -s main.py`).
  Python standard library only; deterministic (no clock, environment or
  randomness — decisions depend only on harness bars and account state).
- `vendor/makefun_bars.py` — the kit's Python protocol shim, vendored as the
  kit instructs.
- `.makefun/owner.json` — repository claim file naming the payout wallet.

## Local validation

Graded with the competition kit's `grade-local` on the published dev window;
see the run record kept with the entry for the exact numbers.
