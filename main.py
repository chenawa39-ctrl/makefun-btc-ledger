#!/usr/bin/env python3
"""BTC Ledger bot: capital-preservation trend follower.

Reads one JSON candle per line on stdin (ETH, SOL, RAY quoted in BTC,
prices as pBTC integer strings) and answers each line with exactly one
JSON decision: hold, or buy/sell with a whole-number pct of total
holdings (20..100). Paper trading only; no network, no randomness.

Idea: the score is final BTC x (1 - worst drawdown), every trade pays
0.3%, and doing nothing ranks below every bot that traded. So the bot
mostly sits in BTC, takes at most one position at a time, only on a
confirmed multi-hour uptrend against BTC, sizes it modestly, and exits
on a trailing stop / trend break / time stop. If no trend ever
qualifies, one minimal 20% round trip late in the window keeps the
entry prize-eligible at a cost of roughly 0.12% of equity in fees.
"""

import json
import sys

# Per-asset parameters: (momentum_16 threshold, EMA-spread threshold,
# trailing-stop fraction, hard-stop fraction). RAY is far more volatile
# against BTC than ETH, so its hurdles and stops are wider.
PARAMS = {
    "ETH": (0.010, 0.0030, 0.012, 0.018),
    "SOL": (0.014, 0.0040, 0.016, 0.024),
    "RAY": (0.022, 0.0070, 0.025, 0.036),
}
DEFAULT_PARAMS = (0.016, 0.0050, 0.018, 0.027)

WARMUP = 36          # bars per asset before any trend entry (9 hours)
FAST = 12            # fast EMA span (3 hours)
SLOW = 36            # slow EMA span (9 hours)
MOM_BARS = 16        # momentum lookback (4 hours)
MAX_HOLD = 64        # time stop in bars (16 hours)
COOLDOWN = 16        # bars after an exit before re-entering that asset
NO_ENTRY_AFTER = 248 # bar index; window is 288 steps
FORCE_AT = 232       # if still no trade, take a minimal one here
FORCE_HOLD = 8       # bars to hold the forced eligibility trade


class AssetState:
    __slots__ = ("closes", "ema_fast", "ema_slow", "cooldown_until")

    def __init__(self):
        self.closes = []
        self.ema_fast = None
        self.ema_slow = None
        self.cooldown_until = -1

    def update(self, close):
        self.closes.append(close)
        for attr, span in (("ema_fast", FAST), ("ema_slow", SLOW)):
            prev = getattr(self, attr)
            if prev is None:
                setattr(self, attr, close)
            else:
                k = 2.0 / (span + 1)
                setattr(self, attr, prev + k * (close - prev))

    @property
    def bars(self):
        return len(self.closes)

    def momentum(self):
        if len(self.closes) <= MOM_BARS:
            return 0.0
        ref = self.closes[-1 - MOM_BARS]
        if ref <= 0:
            return 0.0
        return self.closes[-1] / ref - 1.0


class Bot:
    def __init__(self):
        self.assets = {}
        self.position = None      # dict: asset, entry_close, peak, entry_bar, forced
        self.traded = False       # a buy order has been sent (fills next bar)
        self.pending_exit = False

    def decide(self, asset, close):
        st = self.assets.setdefault(asset, AssetState())
        st.update(close)
        bar = st.bars - 1
        mom_thr, spread_thr, trail, hard = PARAMS.get(asset, DEFAULT_PARAMS)

        # --- manage an open position in this asset ---
        if self.position is not None and self.position["asset"] == asset:
            pos = self.position
            if close > pos["peak"]:
                pos["peak"] = close
            held = bar - pos["entry_bar"]
            exit_now = False
            if pos["forced"]:
                exit_now = held >= FORCE_HOLD
            elif close <= pos["peak"] * (1.0 - (trail * 0.5 if pos["peak"] >= pos["entry_close"] * 1.03 else trail)):
                # Once up 3%+, halve the trailing stop to lock in gains;
                # score penalises drawdown, so protect a winning trade.
                exit_now = True
            elif close <= pos["entry_close"] * (1.0 - hard):
                exit_now = True
            elif held >= MAX_HOLD:
                exit_now = True
            elif held >= 8 and st.ema_fast < st.ema_slow and st.momentum() < 0:
                exit_now = True
            if exit_now:
                # Sell 100% of holdings: the harness caps the sale at the
                # whole position, so this always closes it fully.
                self.position = None
                st.cooldown_until = bar + COOLDOWN
                return {"action": "sell", "pct": 100}
            return {"action": "hold"}

        # --- one position at a time; other assets wait ---
        if self.position is not None:
            return {"action": "hold"}

        # --- trend entry ---
        if WARMUP <= bar <= NO_ENTRY_AFTER and bar > st.cooldown_until:
            mom = st.momentum()
            spread = (st.ema_fast / st.ema_slow - 1.0) if st.ema_slow else 0.0
            if (
                mom >= mom_thr
                and spread >= spread_thr
                and close > st.ema_fast > st.ema_slow
                and close <= st.ema_fast * 1.02
            ):
                # Extension guard: do not chase a close already >2%
                # above the fast EMA; late entries eat the pullback.
                pct = 40 if mom >= 2.0 * mom_thr else 30
                self.position = {
                    "asset": asset,
                    "entry_close": close,
                    "peak": close,
                    "entry_bar": bar,
                    "forced": False,
                }
                self.traded = True
                return {"action": "buy", "pct": pct}

        # --- eligibility trade: never traded and window running out ---
        if not self.traded and bar >= FORCE_AT:
            self.position = {
                "asset": asset,
                "entry_close": close,
                "peak": close,
                "entry_bar": bar,
                "forced": True,
            }
            self.traded = True
            return {"action": "buy", "pct": 20}

        return {"action": "hold"}


def main():
    bot = Bot()
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        decision = {"action": "hold"}
        if line:
            try:
                candle = json.loads(line)
                asset = str(candle.get("asset", ""))
                close = float(candle.get("close", 0))
                if asset and close > 0:
                    decision = bot.decide(asset, close)
            except Exception:
                decision = {"action": "hold"}
        out.write(json.dumps(decision) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
