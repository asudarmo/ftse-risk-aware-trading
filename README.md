# FTSE 350 Strategy with Rate Regimes and a Tail-Risk Overlay

Work in progress. Capstone project for the DataTalksClub Stock Market Analytics Zoomcamp 2026.

The project predicts which FTSE 350 stocks will beat the FTSE All-Share over the next 20 trading days, adds
Bank of England rate and gilt-curve features, and sizes positions with a model of large losses. It runs on
Databricks Free Edition, and locally from files that you download yourself.

This is a research project. It is not investment advice and places no real orders.

## Data and licensing

Prices come from Yahoo Finance through yfinance, for non-commercial research only. No Yahoo-derived data
(prices, returns or features) is published here. You create your own files with one download. Production use
would need a licensed data vendor.

## Known limitations

The stock universe is today's FTSE 350 without investment funds, applied to past years. This survivorship bias
has two effects.

- It biases the tail-risk model towards fewer and smaller large losses, so actual against expected losses will
  look better than they should.
- It flatters comparisons with the FTSE All-Share, which held companies that later failed and did not yet hold
  companies that were added later.

The test-period results are also reported using only the companies that were members in January 2022.

## Findings so far

**Headline: most of the apparent return came from survivorship bias.** The universe is today's FTSE 350 without
investment funds. On January 2022 members only (196 of 350 with prices), the chosen strategy's test CAGR falls to
about zero, and the test CAGR falls for 12 of 16 strategies. The benchmark is not affected. The true effect may be
larger. Of the 154 members without prices, 54 are funds excluded as in gate 1, but 100 are no longer in the indices
and have no prices, so delisted losers are missing from both runs. The rerun uses only companies in the gate 1
universe, so it excludes investment funds like the main run.

**The chosen strategy** (gate 6, picked on validation by Sharpe ratio) is the random forest, refitted yearly, with
a stop-loss at a 10% fall, position sizes cut by expected loss, and fewer new positions while Bank Rate rises
(sim4). It has a smaller drawdown than the total-return benchmark FTAL.L but a lower CAGR and a lower Sharpe ratio
on test, so it does not meet the course's exceptional-profitability point. It is invested on average 40% of days
on validation and 37% on test. Against FTAL.L held at the same average exposure (the rest in cash), the
strategy earned slightly more on test (CAGR 5.2% against 4.0%) but with a deeper drawdown (-10.8% against -5.0%)
and a lower Sharpe ratio (0.63 against 0.87). It does not beat the benchmark on that comparison. On validation it
was ahead on all three (CAGR 6.6% against 2.4%, Sharpe 0.85 against 0.39, drawdown -11.7% against -15.6%).

**All 16 strategies.** The best strategy on test ranked fifth on validation, so rankings are unstable when the
signal is this weak.

| Validation rank | Model | Fit | Strategy | Validation Sharpe | Test CAGR | Test Sharpe | Test max drawdown |
|---|---|---|---|---|---|---|---|
| 1 (chosen) | Random forest | walk-forward | sim4 | 0.85 | 5.2% | 0.63 | -10.8% |
| 2 | Random forest | walk-forward | sim1 | 0.79 | 9.8% | 0.58 | -29.0% |
| 3 | Random forest | fixed | sim4 | 0.79 | 7.1% | 0.54 | -18.4% |
| 4 | Random forest | walk-forward | sim3 | 0.76 | 6.6% | 0.66 | -14.9% |
| 5 | Random forest | fixed | sim3 | 0.66 | 14.5% | 0.84 | -19.9% |
| 6 | Random forest | fixed | sim1 | 0.66 | 11.8% | 0.65 | -24.3% |
| 7 | One-signal baseline | fixed | sim1 | 0.45 | 8.5% | 0.42 | -38.2% |
| 8 | One-signal baseline | walk-forward | sim1 | 0.45 | 8.5% | 0.42 | -38.2% |
| 9 | One-signal baseline | walk-forward | sim2 | 0.37 | 7.7% | 0.40 | -43.1% |
| 10 | One-signal baseline | fixed | sim2 | 0.37 | 8.8% | 0.43 | -37.6% |
| 11 | One-signal baseline | walk-forward | sim3 | 0.32 | 3.3% | 0.49 | -10.1% |
| 12 | One-signal baseline | fixed | sim3 | 0.29 | 4.1% | 0.60 | -9.8% |
| 13 | One-signal baseline | walk-forward | sim4 | 0.26 | 3.0% | 0.52 | -6.8% |
| 14 | One-signal baseline | fixed | sim4 | 0.23 | 3.7% | 0.62 | -6.6% |
| 15 | Random forest | walk-forward | sim2 | 0.00 | 0.0% | 0.00 | 0.0% |
| 16 | Random forest | fixed | sim2 | -0.13 | -1.2% | -0.35 | -10.6% |
| n/a | FTAL.L total return | n/a | n/a | 0.39 | 10.7% | 0.87 | -13.2% |

- The return signal is weak. No model clearly beats a one-signal baseline (relative 20-day return within the
  sector) on validation, so the baseline is the model for threshold strategies. The random forest, the course
  model, is used for top-k strategies.
- Bank of England features did not improve the return model (XGBoost with and without them). They are tested
  again in the tail-risk model.
- XGBoost looked best in the tuning folds and worst on test, a sign of overfitting to the training era with a
  weak signal.
- The tail-risk model (a 10% fall within 20 days, which is also the stop-loss level) ranks stocks well, with
  a daily AUC of about 0.7. It is better calibrated without the macro features, so they are left out.
- The full tail-risk model adds a small steady gain over volatility alone. Daily AUC on validation is 0.695
  against 0.650 for 20-day volatility (a gain of 0.046) and 0.682 for 60-day volatility (a gain of 0.013). Most of
  the ranking comes from volatility.
- Test A/E of 1.07 means slightly more large losses than expected, which is consistent with survivorship bias.
- Turnover counts buys plus sells against average equity, so a full replacement of the portfolio every month is
  24 times a year.
- Test results were viewed before some M6 design changes were made (rank features, macro changes, walk-forward
  refits, low-turnover rules). Every variant is chosen on validation only.

The full README (problem, data, method, results, how to reproduce) will be written in M8.
