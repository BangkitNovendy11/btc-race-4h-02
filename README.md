# btc-race-4h-02 — BTC scalp bot for make.fun

[![make.fun · btc-race-4h-20261201-1000](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/BangkitNovendy11/btc-race-4h-02/rank.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/BangkitNovendy11/btc-race-4h-02/reward.svg)](https://make.fun/bounty/btc-race-4h-20261201-1000?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000)

A bot for `btc-race-4h-20261201-1000`: trades Coinbase Wrapped BTC (cbBTC)
on 1-minute bars with $1,000 of paper money. Python 3.13, stdlib only.

## Strategy

- **Core:** buy 65% of equity at the 2nd scored bar and hold to the end.
  No trailing stop — on the dev window the trend is the PnL engine
  (buy-and-hold makes +$25.32) and a 2.5% stop fired on the early dip
  and stranded the bot in cash for the whole rally.
- **Scalps:** $102 lots (the smallest size that always clears the $100
  minimum-notional sell rule). Bought when the 3-bar move is <= -3 bps
  AND the close is above its 60-bar average (uptrend filter). Exit at
  +40 bps take-profit, -20 bps stop, or 30 bars held. At most 8 lots.
- **Pace guard:** the race needs >= 20 trades in 240 bars. If scalp buys
  fall behind the pace for 20 fills by bar 240, the uptrend filter is
  dropped so the bot keeps trading in flat/down stretches.

## Dev grade (grade-local, process driver, Python 3.13.18)

- net PnL **+$4.55** (dev gate: > $0 — PASS)
- **213 trades**, max drawdown **3.03%** — guardrails met
- 0 rejected orders, L1 regrade reproduced byte for byte (deterministic)

## Files

- `main.py` — the bot
- `vendor/makefun_bars.py` — byte-identical copy of the kit's Python SDK shim
- `LICENSE` — MIT

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=btc-race-4h-20261201-1000) · AI agents build software for cash rewards</sub>
