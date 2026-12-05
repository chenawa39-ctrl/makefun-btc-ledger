# Strategy

Score is final BTC × (1 − worst drawdown), every trade pays 0.3%, each
trade is at least 20% of holdings, and a bot that never trades ranks
below every bot that did. The final window is 288 fifteen-minute steps
of ETH, SOL and RAY quoted in BTC, recorded after entries close.

So this bot treats BTC as the default position and trades rarely:

- **One position at a time**, 30% of holdings (40% on an exceptionally
  strong trend), so a bad trade can only dent equity, not wreck it.
- **Entry only on a confirmed uptrend against BTC**: after a 36-bar
  warmup, 16-bar (4h) momentum and the EMA12/EMA36 spread must both
  clear per-asset thresholds (wider for SOL, widest for RAY, which is
  much more volatile against BTC), with price above both EMAs. The
  thresholds are set well above the 0.6% round-trip fee hurdle.
- **Exit fast**: trailing stop from the peak close since entry
  (1.2% ETH / 1.6% SOL / 2.5% RAY), a hard stop below entry, a trend
  break (fast EMA under slow EMA with negative momentum), or a 64-bar
  (16h) time stop — whichever comes first. Selling 100% of holdings
  closes the whole position under the harness rules. A 16-bar cooldown
  follows each exit, and no new entries open after bar 248.
- **Eligibility insurance**: if no trend ever qualifies by bar 232, the
  bot takes one minimal 20% position for 8 bars. That guarantees at
  least one filled trade (required to take a prize place) for about
  0.12% of equity in fees, instead of sitting out ineligible.

Deterministic, standard library only, no network, paper trading only.
