"""btc-race-4h-20261201-1000 — BTC scalp bot (Python 3.13, stdlib only).

Design (tuned on the frozen 24h dev window with an offline replay that
mirrors the protocol's fill model, then verified with grade-local):

- Core: buy 65% of equity at the 2nd scored bar and hold it to the end.
  No trailing stop: on this window the trend is the PnL engine
  (buy-and-hold makes +$25.32) and a 2.5% stop fired on the early dip
  and stranded the bot in cash for the whole rally.
- Scalps: $102 lots (the smallest size that always clears the $100
  minimum-notional sell rule: at the -20 bps stop a lot is still worth
  ~$101.80 at the latest close). A lot is bought when the 3-bar move is
  <= -3 bps AND the close is above its 60-bar average (uptrend filter:
  dip-buying in a falling market bled money in the early dev hours).
  It exits at +40 bps take-profit, -20 bps stop, or 30 bars held.
  At most 8 scalp lots open; cash (35% after the core) is the real cap.
- Pace guard: the race needs >= 20 trades in 240 bars. If scalp buys
  fall behind the pace for 20 fills by bar 240 (fewer than 0.8 * i / 12
  by bar i >= 60), the uptrend filter is dropped so the bot keeps
  trading in flat/down stretches instead of going quiet. The guard
  only bites in slow windows; in a trending window fills run ahead of
  pace and it never fires.
- No loss cap on the overlay: a -$10 cap in an earlier design tripped
  in the first 480 bars and silenced the bot for the rest of the run.

Lots are reconstructed from fills, never from intentions: a rejected
buy creates no lot; a lot is sold by its filled qty. Orders carry
max_slippage_bps 100; at most a handful of orders per reply.

Determinism: a pure function of the bar stream (closes history, fills,
counters). No clock, no network, no environment, no randomness.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
PRICE_SCALE = 5
QUOTE_PER_USD = 1_000_000

CORE_NUM = 65
CORE_DEN = 100
MAX_SLIPPAGE_BPS = 100
MIN_NOTIONAL = 100_000_000  # $100, the contest's minimum buy

DIP_BPS = 3        # 3-bar move at or below -3 bps triggers a scalp buy
TP_BPS = 40        # take profit
SL_BPS = 20        # stop loss
HOLD_BARS = 30     # max bars a scalp lot is held
LOT_SIZE = 102_000_000  # $102
MAX_LOTS = 8
TREND_BARS = 60    # scalp only when close is above this average
PACE_START = 60    # pace guard starts at this scored bar
# Behind pace when scalp buys < i / 15 (the pace for 20 fills by bar 240,
# times 0.8): 15 * scalp_buys < i, exact integer form.


class Bot:
    def __init__(self):
        # Close in USD per scored bar index (appended once per scored batch).
        self.closes = []
        # Active lots: {id, qty, entry_usd, ebar, tag, cost_units}.
        self.lots = []
        # Lots whose sell was sent and whose fill has not arrived yet.
        self.exiting = {}
        self.core = "waiting"  # waiting | pending | held
        self.peak = 0.0
        self.scalp_buys = 0    # filled scalp buys, for the pace guard
        self.pending_buy = {}  # client_id -> {tag, ebar}
        self.next_n = 1

    def _cid(self, prefix):
        cid = "%s%d" % (prefix, self.next_n)
        self.next_n += 1
        return cid

    def _fold_fills(self, batch):
        for f in batch.get("fills", []):
            cid = f.get("client_id", "")
            if cid.startswith("_"):
                continue  # flatten close: nothing to track
            if f.get("status") != "filled":
                if cid in self.pending_buy:
                    info = self.pending_buy.pop(cid)
                    if info["tag"] == "core":
                        self.core = "waiting"  # retry the core buy next bar
                elif cid in self.exiting:
                    # Sell rejected: the lot is still open.
                    self.lots.append(self.exiting.pop(cid))
                continue
            if f.get("side") == "buy":
                info = self.pending_buy.pop(cid, None)
                if info is None:
                    continue
                self.lots.append({
                    "id": cid,
                    "qty": int(f["qty"]),
                    "entry_usd": int(f["price"]) / 10 ** PRICE_SCALE,
                    "ebar": info["ebar"],
                    "tag": info["tag"],
                    "cost": int(f["notional_quote_units"]),
                })
                if info["tag"] == "core":
                    self.core = "held"
                    # Peak starts at the decision bar's close.
                    self.peak = self.closes[info["ebar"]]
                else:
                    self.scalp_buys += 1
            else:  # sell fill
                lot = self.exiting.pop(cid, None)
                if lot is None:
                    continue

    def on_batch(self, state, batch):
        self._fold_fills(batch)
        if state.warming_up:
            return []
        bars = [b for b in batch.get("bars", []) if b.get("symbol") == SYMBOL]
        if not bars:
            return []
        close_usd = int(bars[0]["c"]) / 10 ** PRICE_SCALE
        self.closes.append(close_usd)
        i = len(self.closes) - 1

        if self.core == "waiting":
            if i == 1:
                notional = min(state.equity * CORE_NUM // CORE_DEN, state.cash)
                if notional >= MIN_NOTIONAL:
                    cid = self._cid("core")
                    self.pending_buy[cid] = {"tag": "core", "ebar": i}
                    self.core = "pending"
                    return [{"side": "buy", "symbol": SYMBOL, "client_id": cid,
                             "notional_quote_units": notional,
                             "max_slippage_bps": MAX_SLIPPAGE_BPS}]
            return []
        if self.core == "pending":
            return []

        # Core is held: track the peak (informational; no stop on the core).
        self.peak = max(self.peak, close_usd)
        c = close_usd
        orders = []
        # Exits: reverse lot order, as in the analysis.
        for lot in reversed(list(self.lots)):
            if lot["tag"] != "scalp":
                continue
            chg = (c / lot["entry_usd"] - 1) * 10000
            if chg >= TP_BPS or chg <= -SL_BPS or (i - lot["ebar"]) >= HOLD_BARS:
                cid = self._cid("x")
                self.exiting[cid] = lot
                self.lots.remove(lot)
                orders.append({"side": "sell", "symbol": SYMBOL, "client_id": cid,
                               "qty": lot["qty"],
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
        # Entries: dip buy in an uptrend, or behind pace (guard drops the filter).
        n_scalp = sum(1 for x in self.lots if x["tag"] == "scalp")
        if n_scalp < MAX_LOTS and i >= 3 and state.cash >= LOT_SIZE:
            move3 = (c / self.closes[i - 3] - 1) * 10000
            trig = move3 <= -DIP_BPS
            if trig and TREND_BARS > 0:
                w = self.closes[-TREND_BARS:]
                behind = i >= PACE_START and self.scalp_buys * 15 < i
                if len(w) < TREND_BARS or (c < sum(w) / len(w) and not behind):
                    trig = False
            if trig:
                cid = self._cid("b")
                self.pending_buy[cid] = {"tag": "scalp", "ebar": i}
                orders.append({"side": "buy", "symbol": SYMBOL, "client_id": cid,
                               "notional_quote_units": LOT_SIZE,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
        return orders


makefun_bars.run(Bot().on_batch)
