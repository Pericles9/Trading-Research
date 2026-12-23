# Buying a rise that is speeding up, selling on order imbalance (2026-12-22)

**In one paragraph.** It does not beat random trades. Before the spread the rule makes 9 to 16 bp a trade, and buying the same stock on the same day at a random moment makes 13 to 15. After the spread the rule loses 63 to 71 bp and random buys lose 55 to 56, because a rise that is
speeding up comes with a wider spread. Selling on imbalance is not reliably better than shuffling the sell times: two of six exit tests worked in the first half of 2023 and none in the second. None of the 12 registered tests passed, so 2024 was not read for this rule.

- Plan: `config/accel_imbalance.json`, committed before any result; the code was committed before the 2023 run.
- Code: `research/databento_mbo/accel_imbalance/{run,analyze,before_spread,open_check,charts}.py`, playing the Terminal strategy `agent_accel_imbalance`.
- Numbers: `results_2023.json`, `before_spread_2023.json`, `open_check_2023.json`. Charts: `charts/01_against_random`, `02_distribution`, `03_opening_half_hour`.

## 1. The rule

- **Buy** (at the ask) the first moment the mid's return over the last w seconds is at least twice its return over the w seconds before, both up, together at least 1% and at least twice the spread. w = 15, 30, 60 s. Spread at most 100 bp, 08:00-15:30 ET.
- **Sell** at the first 5 s step where net buying on Nasdaq over the last 10 s is at or below -0.6; 3% stop, 5 minutes at most. Either at the bid, or with a resting order one spread above the entry price as well.
- 2,973 stock-days of 2023, none failed: 21,839 / 27,904 / 32,014 trades for w = 15 / 30 / 60. The three sets overlap. About 87% leave on the imbalance signal, after a median 20-25 s.

## 2. The control is randomness

- **Random buy, same day:** 10 per trade, same stock and day, clock times dealt from the rule's own habits on the sample days, same exits.
- **Random buy, soon after:** 10 per trade, 6 to 66 minutes later. Never before the trade: a moment picked there would know the rise that follows.
- **Shuffled exit:** the same buys, with the sell times dealt out among the trades.
- **Does the test itself mistake noise for signal?** Known-random trades were run through it: random buys looked like a signal in 10 of 240 tries (4%), shuffled exits in 2 of 240 (1%). About 2.5% is expected.

## 3. Result (`charts/01_against_random.html`, `charts/02_distribution.html`)

Mean bp per trade, sold at the bid, Jan-Jun / Jul-Dec 2023:

| | 15 s | 30 s | 60 s |
|---|---|---|---|
| Trades | 11,430 / 10,409 | 14,673 / 13,231 | 16,757 / 15,257 |
| **Before the spread:** the rule | +11.7 / +9.1 | +13.5 / +11.2 | +15.9 / +12.7 |
| random buy, same day | +14.6 / +12.6 | +13.5 / +13.3 | +14.4 / +13.9 |
| random buy, soon after | +9.0 / +9.0 | +8.8 / +9.4 | +9.6 / +9.8 |
| **After the spread:** the rule | -69.6 / -71.1 | -65.6 / -68.7 | -62.9 / -66.7 |
| random buy, same day | -55.6 / -56.4 | -55.6 / -55.4 | -54.9 / -55.2 |
| random buy, soon after | -60.6 / -59.1 | -60.5 / -59.8 | -59.8 / -60.0 |
| same buy, shuffled exit | -71.4 / -70.1 | -68.2 / -69.7 | -65.9 / -68.3 |

- **Entry:** after the spread, worse than both kinds of random buy in every case; against same-day random the interval is wholly below zero in all 12. Before the spread there is no difference from same-day random in any window or half. Against random buys soon after, it was ahead before the spread at 30 s and 60 s in the first half (+4.6 and +6.2) but not in the second (+1.9 and +3.0, intervals touching zero).
- **Exit:** over shuffled sell times, +1.7 / -1.0, +2.6 / +1.0, +2.9 / +1.5 (15, 30, 60 s) bp. The 30 s and 60 s versions cleared the first half and not the second.
- **Resting sell order:** 22-25% of trades sold on it. Net -73.1 / -74.9, -69.5 / -73.1, -68.5 / -70.9: worse than selling at the bid, because it caps the winners and leaves the losers.
- About one trade in five makes money when sold at the bid, one in three with the resting order.

## 4. A lead that was noise (`charts/03_opening_half_hour.html`)

Looking through spread, price and time of day afterwards, one group stood out: between 09:30 and 10:00 the 60 s rule beat its random partners by +29 and +19 bp before the spread, in both halves. Those partners were not held to that half hour. Against random buys inside the same half hour:

| Before the spread, Jan-Jun / Jul-Dec | 15 s | 30 s | 60 s |
|---|---|---|---|
| the rule | +27.7 / +13.1 | +26.0 / +20.5 | +40.3 / +28.0 |
| random buy, the rule's days | +34.7 / +22.8 | +37.4 / +24.6 | +34.9 / +27.6 |
| random buy, every day | +47.4 / +37.9 | same | same |

- The rule is not better. Buying anything in that half hour went up on these days, because every stock-day here is one that rose 30%. That drift is hindsight, not an edge.
- One comparison still leans the rule's way at 60 s: +24 / +21 bp over random buys at least 6 minutes later in the same half hour. Later means further from the open, so it mixes the rule with the clock. Even taken at face value those trades lose 46 to 57 bp after the spread.

## 5. Limits

- Decisions are every 5 s and a buy fills one second after the rise is visible; anything faster is not tested. Only one definition of speeding up and one of selling were tried.
- Only Nasdaq's orders are seen. The resting order fills only on trades through its price, which is on the strict side.
- 2023 had already been used for the imbalance studies.

## 6. Not tried

Buying with a resting order instead of crossing the spread. The bar is now clear: any version has to beat random buying on the same days before the spread, and by more than the spread.
