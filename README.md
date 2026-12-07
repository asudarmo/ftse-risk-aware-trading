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

The full README (problem, data, method, results, how to reproduce) will be written in M8.
