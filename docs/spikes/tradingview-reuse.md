# Spike: reuse TradingView and quant libraries without replacing TD9

**Recommendation:** Keep Python as the research engine and use native TradingView Pine as an independent check of TD9 signals and fills. Add no runtime dependency for this check. This is a feasibility assessment; no Pine strategy or cross-platform run has been completed.

## What already works here

- [`signals_at_open`](../../strategy_backtesting/td9.py) implements **Setup only**, not the full Sequential Countdown: it compares adjusted closes four bars apart, resets on equality, and maps the ninth qualifying close to the next session open (the next week’s first session for weekly setups).
- [`backtest`](../../strategy_backtesting/engine.py) accepts a date-to-signal map, so other indicators can feed the same simulator without changing order accounting. It handles whole shares, partial trims, fixed fees, adverse slippage, and dividends paid to overnight holders. For parity, freeze the sizing rather than rerunning [`optimize.py`](../../strategy_backtesting/optimize.py).
- The [S&P 500 report](../../pages/research/sp500-td9/index.html) found that its highest-median-Sharpe variant beat same-stock buy-and-hold in only **77 of 503** cases. That was a screen of one dated roster replayed backward, not an out-of-sample portfolio test. Historical membership, common evaluation windows, and corporate-action coverage are bigger gaps than simulator choice.

## What to take from the GitHub scan

| Candidate | Fit in this repo |
| --- | --- |
| [TradingView Pine](https://www.tradingview.com/pine-script-docs/concepts/strategies/) | First choice for a second implementation. Port the repo’s exact Setup rules to native Pine v6; do not assume a community “TD Sequential” script uses the same rules. No need for [PineTS](https://github.com/LuxAlgo/PineTS) while native TradingView is available. |
| [TA-Lib](https://github.com/TA-Lib/ta-lib-python) | Add only when testing a concrete standard-indicator baseline or filter, such as RSI. Keep TD9 in `td9.py`; align warm-up and next-open timing before comparison. |
| [VectorBT](https://github.com/polakowo/vectorbt) | Consider for large indicator/parameter sweeps only if profiling shows the current loop is a bottleneck. Replay finalists in the local engine. Review the [Commons Clause](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md) before selling a product that substantially derives its value from VectorBT. |
| [ML4T Diagnostic](https://github.com/ml4t/diagnostic) | Useful if the research evolves into ranking a universe by signal strength. For TD9 sizing, first repeat the existing train/holdout process over multiple chronological windows. |
| [LEAN](https://github.com/QuantConnect/Lean), [Backtesting.py](https://github.com/kernc/backtesting.py) | Don’t migrate. LEAN earns its setup cost if brokerage or multi-asset execution becomes a requirement; Backtesting.py duplicates the current single-ticker replay. Crypto and order-book engines do not address this workflow. |

## What a TradingView membership buys

Use standard daily or weekly candles and the native Strategy Report. [Deep Backtesting](https://www.tradingview.com/support/solutions/43000666265-how-deep-backtesting-works/) is available on **Premium and higher**; other plans can use the chart-loaded history. Where the plan permits, [chart CSV](https://www.tradingview.com/support/solutions/43000537255-how-to-export-chart-data/) includes indicator plots and [Strategy Report CSV](https://www.tradingview.com/support/solutions/43000613680-how-can-i-export-strategy-data/) exports the List of Trades separately. Use these as manual comparison references. Membership [does not provide a market-data or indicator API](https://www.tradingview.com/support/solutions/43000474413-i-need-access-to-your-api-in-order-to-get-data-or-indicator-values/); don’t add session scraping or make TradingView the bulk backtest data source.

## Smallest useful proof

1. Compare one fixed-share setup on **STX daily**, then the frozen **QQQ and SPY weekly 100% buy / 10% trim** variant. Match the listing, regular session, available warm-up, and date range. Include the [holiday-shortened-week case](../../tests/test_td9.py#L10) and verify a nine-count triggers only once.
2. Compare **setup dates and directions first**. Calculate only on confirmed bars. Match the [dividend-adjustment convention](https://www.tradingview.com/support/solutions/43000590597-how-to-adjust-data-for-dividends/) for the signal; do not assume a dividend-adjusted chart also supplies the raw opens the Python replay uses for fills.
3. Then compare **fill date, side, whole-share quantity, and price** where the inputs match. Leave Pine’s same-close fill option off so a close-confirmed market order goes to the next open. Weekly fills should land on the first actual session. Compare P&L only after accounting for sizing, dividends, and fees; the local ratio rule sizes buys at the execution open, so an order sized at Pine’s signal close can legitimately differ on a gap.

**Pass criterion:** With matching inputs, setup dates and scheduled next-open fill dates agree. Explain actual fill, size, price, and equity differences with a specific data or emulator assumption before relying on the comparison. Keep raw chart downloads and account details out of `pages/`.
