# Order imbalance as an exit signal (2026-12-22)

**In one paragraph.** One of the three exit rules works, and it is confirmed on 2024: when a confirmed-leg trade reaches its time exit, waiting while buyers are still pressing (60 s at most) adds
+3.1 / +2.4 bp per trade in the two halves of 2023 and +1.3 bp in 2024, and +1.4 bp on tickers first seen in 2024. The gain is real and far too small to matter: those trades lose about 100 bp each. Leaving early
on strong selling looks bigger (+8 bp in 2024) but failed the registered test, and about two thirds of it also appears with a signal from 30 minutes earlier. Cutting a trade when all three signals
sell does not help the existing entries reliably and clearly hurts a position bought at the open. No losing entry became a winner.

- Plan: `config/imbalance_exit.json` (hash 2322ad650b51), committed before any trade result. The 2023 read was committed before 2024 was opened; 2024 was read once.
- Code: `research/databento_mbo/imbalance_exit/{run,analyze,charts}.py`, playing the Terminal strategy `agent_imbalance_exit` through the Terminal's execution engine.
- Numbers: `results_2023.json`, `results_2024.json`. Charts: `charts/01_gain`, `02_distribution`, `03_level`, `04_where`.

## 1. What was run

- **Days:** 2,973 of 2023 and 5,041 of 2024, all with a bought Nasdaq order file, all with a +30% move. None failed.
- **Entries, long only, 08:00-15:30 ET:** buy the open and hold 30 minutes (2,658 / 4,634 trades in 2023 / 2024); buy when a leg up is confirmed (5% off the 10-minute low) and hold 5 minutes (25,853 / 49,256);
  the six long entries already in the Terminal with their own stops and exits (8,800 / 16,527).
- **Rules:** *wait*: at the planned exit, stay while the last 10 s of trading are strongly buying, 60 s at most. *Early*: in the last 2 minutes, leave at the first strong selling. *Cut*: leave as soon as net buying,
  order flow and resting orders all show strong selling. *All*: the three together. Stops are never delayed.
- Every rule trades exactly the same entries, so each trade is compared with itself. Bought at the ask, sold at the bid, one second after the signal (0.5 s to see it, 0.5 s to act), no fees.
- **The comparison that matters** is with leaving at the same number of seconds without the signal, because leaving a falling stock sooner looks clever by itself.

## 2. Result (`charts/01_gain.html`, `charts/02_distribution.html`)

Net bp per trade gained over the same trade without the rule; in brackets the part left after subtracting "same seconds, no signal". A test passes only if both are above zero with 95% intervals (whole tickers as the unit) in both halves of 2023, and the first half survives a correction for 12 tests.

| Entry | Rule | Jan-Jun 2023 | Jul-Dec 2023 | 2024 | 2023 test |
|---|---|---|---|---|---|
| Confirmed leg | wait | +3.1 (+2.9) | +2.4 (+2.2) | **+1.3 [0.8, 1.9] (+1.4 [0.9, 1.9])** | **passed; confirmed** |
| Confirmed leg | early | +4.8 (+8.4) | +7.7 (+8.4) | +8.2 [5.3, 10.9] (+9.2) | failed: first-half gain [-0.2, 9.7] |
| Confirmed leg | cut | +0.3 (+1.0) | +1.5 (+1.9) | +0.7 (+1.1) | failed |
| Confirmed leg | all | +4.9 (+9.0) | +8.3 (+9.5) | +8.3 (+9.6) | failed: first-half gain [-0.2, 9.7] |
| Buy the open | wait | +3.2 (+2.2) | -0.6 (-0.5) | +2.4 (+2.2) | failed |
| Buy the open | early | +12.8 (+12.9) | +2.4 (+4.7) | +3.2 (+8.6) | failed |
| Buy the open | cut | -43.3 (+9.6) | -35.9 (+5.2) | -42.7 (+1.6) | failed: it costs money |
| Buy the open | all | -32.1 (+20.9) | -34.8 (+8.2) | -38.6 (+10.2) | failed: it costs money |
| Six entries | wait | +0.4 (+0.4) | 0.0 (+0.1) | +0.3 (+0.3) | failed |
| Six entries | early | +4.1 (+3.2) | +2.4 (+1.8) | +4.4 [2.0, 7.2] (+2.8) | failed |
| Six entries | cut | +1.9 (+1.4) | +2.4 (+1.5) | +1.8 (+1.0) | failed |
| Six entries | all | +5.9 (+4.5) | +4.0 (+2.5) | +5.7 [2.9, 8.7] (+3.4) | failed: second half |

- **Waiting on a leg** moves about one trade in six, by a median 10 seconds. The trades it moves gain +18 / +14 bp in 2023 and +7 bp in 2024. On tickers first seen in 2024: +1.4 [0.7, 2.3] per trade (n 16,992). The effect in 2024 is about half that of 2023.
- Rows marked failed that look good in 2024 are not confirmations: they did not earn the 2024 read. They are the natural thing to test next on data that has not been used.

## 3. Is it the signal? (controls)

- **Buying and selling swapped:** every rule on a confirmed leg turns into a loss in all three periods (wait -1.6 / -2.0 / -1.8, early -12.6 / -8.7 / -7.9, cut -9.7 / -7.3 / -8.2 bp per trade). The direction matters.
- **Signal from 30 minutes earlier:** wait gives +0.4 / -0.3 / -0.5, so nothing, as it should. **Early gives +2.1 / +6.4 / +5.7**: a stale signal earns much of the same gain. So most of the early rule's gain is not
  about what sellers are doing right now, and this study does not say what it is.
- The entries, the exit points and the prices were checked: exit points against a plain loop, the driver against the Terminal strategy trade by trade, the signal against the imbalance study (116,406 values, no differences), and the
  strategy against runs cut at a clock (no look-ahead).

## 4. Does anything make money? (`charts/03_level.html`)

Mean net bp per trade, Jan-Jun 2023 / Jul-Dec 2023 / 2024:

| Entry | No rule | Best-looking rule |
|---|---|---|
| Confirmed leg | -81 / -117 / -98 | -76 / -108 / -90 (all) |
| Six entries | -101 / -101 / -108 | -96 / -97 / -102 (all) |
| Buy the open | +143 / +125 / +185 | +155 / +128 / +188 (early) |

**Buying the open is not a finding.** These days are in the data because the stock went up 30%, which nobody knows at 09:30. It is here only as a position to time an exit from.

## 5. Where (`charts/04_where.html`; description, not tests)

For legs, waiting helped most in stocks under $1 (+27 / +16 / +15 bp per moved trade over the control). Leaving early helped from 11:30 on (+22 / +16 / +21) and not at all before 10:00.

## 6. Limits

- The six existing entries only trade spreads under 100 bp, which is where the imbalance signal is weakest.
- Exits are checked every 5 s, so the strongest part of the signal (the next second) is not used. Only Nasdaq's orders are seen. Fills assume the size at the bid is enough.
- The plan spoke of 500 random deals for the same-seconds control; the exact average of all possible deals was used instead.

## 7. Not tried

Selling with a resting order at the ask while buyers press, instead of only waiting (this could save part of the spread, which is where the money is); checking every second; the early rule after 11:30 on unused data.
