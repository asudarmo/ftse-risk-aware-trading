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
- The best strategy on validation (random forest, refitted yearly, with a stop, size cuts and a rate-regime
  filter) kept a smaller drawdown but lagged the total-return benchmark on test. With only January 2022 members
  its test CAGR fell to about zero.
- Turnover counts buys plus sells against average equity, so a full replacement of the portfolio every month is
  24 times a year. 154 of the 350 January 2022 members have no prices in our data (delisted, merged or renamed),
  so the members rerun still flatters the results.
- Test results were viewed before some M6 design changes were made (rank features, macro changes, walk-forward
  refits, low-turnover rules). Every variant is chosen on validation only.

The full README (problem, data, method, results, how to reproduce) will be written in M8.
