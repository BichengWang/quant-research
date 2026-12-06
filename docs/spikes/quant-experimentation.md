# Quantitative experimentation platform

**Decision:** Keep this repository as the place to run reproducible quantitative experiments. Own the input snapshots, execution assumptions, and evidence; reuse external tools where they improve a specific experiment. TD9 is the first strategy, not the scope of the platform. No framework migration or new runtime dependency is proposed by this spike.

## The experiment loop

1. **Define the hypothesis and control.** Choose the universe, signal, benchmark, cost model, and evaluation windows before looking at the holdout. Start with daily and weekly US equities and ETFs.
2. **Freeze the inputs.** [`snapshot.py`](../../quant_research/snapshot.py) freezes a dated roster, price files, and session calendar. Preserve price provenance and corporate-action conventions. If the study claims to represent a changing index, it needs historical membership and delistings; replaying today’s roster is a different experiment.
3. **Replay with the same rules.** [`engine.py`](../../quant_research/engine.py) accepts a date-to-signal map and handles whole shares, next-open execution, fees, slippage, and dividends. New signals can use that input without replacing the simulator. [`optimize.py`](../../quant_research/optimize.py) already supports a chronological train/holdout split for TD9 sizing.
4. **Keep enough evidence to rerun the result.** [`batch.py`](../../quant_research/batch.py) writes a manifest, fills, metrics, coverage, and an HTML report. Keep the snapshot identity, settings, and code revision with the result. Publish only selected findings in [`pages/`](../../pages/index.html), not raw licensed data or vendor exports.

**Research priority:** The [S&P 500 screen](../../pages/research/sp500-td9/index.html) found that the highest-median-Sharpe TD9 variant beat same-stock buy-and-hold in only **77 of 503** cases. It used one dated roster and independent capital per name. Before adding complexity, compare a frozen TD9 rule, a simple trend rule, and buy-and-hold on the same dates and execution assumptions. Report turnover and exposure alongside returns so lower drawdown from sitting in cash is visible. Repeat on untouched windows before drawing a general conclusion.

## GitHub projects worth reusing

Treat this as a shortlist for specific experiments, not a dependency list. Prefer a reference implementation or an offline comparison before adding a package to the core.

| Area | Repositories | What to reuse and when |
| --- | --- | --- |
| Data and calendars | [exchange_calendars](https://github.com/gerrymanoim/exchange_calendars), [ML4T Data](https://github.com/ml4t/data) | Generate or audit US session lists; evaluate provider adapters when a second authorized feed is needed. Keep local snapshot files as the replay input. Neither tool supplies point-in-time membership by itself. |
| Indicator baselines | [TA-Lib](https://github.com/TA-Lib/ta-lib-python), [Pandas TA Classic](https://github.com/xgboosted/pandas-ta-classic), [talipp](https://github.com/nardew/talipp) | Use TA-Lib as a reference for common indicators; use Pandas TA Classic to explore alternatives. Consider talipp only when an experiment needs incremental updates. Match warm-up, missing bars, and the earliest fillable time for every signal. |
| Sweeps and independent replay | [VectorBT](https://github.com/polakowo/vectorbt), [Backtesting.py](https://github.com/kernc/backtesting.py) | Use VectorBT if profiling shows large parameter grids are slow; replay finalists in the local engine. Use Backtesting.py to cross-check a small single-instrument case, not as a second production path. Review VectorBT’s [Commons Clause](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md) before commercial reuse that depends substantially on it. |
| Signal validation and ML | [ML4T Diagnostic](https://github.com/ml4t/diagnostic), [PyBroker](https://github.com/edtechre/pybroker), [Qlib](https://github.com/microsoft/qlib) | Use Diagnostic for cross-sectional signal ranks and selection-bias checks. Borrow PyBroker’s walk-forward examples. Try Qlib in a separate experiment only when there is a defined prediction target and a frozen dataset. |
| Allocation and reporting | [bt](https://github.com/pmorissette/bt), [skfolio](https://github.com/skfolio/skfolio), [QuantStats](https://github.com/ranaroussi/quantstats) | Use bt for a shared-capital ETF rotation comparison and skfolio when weight optimization is the hypothesis. Use QuantStats on an exported daily return series if richer reporting is needed. An average of current per-ticker results is not a portfolio backtest. |
| Brokerage and market microstructure | [LEAN](https://github.com/QuantConnect/Lean), [NautilusTrader](https://github.com/nautechsystems/nautilus_trader), [HftBacktest](https://github.com/nkaz001/hftbacktest) | Benchmark against LEAN if brokerage, options, or multi-asset execution rules matter. Reserve NautilusTrader and HftBacktest for actual tick- or order-book-level hypotheses with suitable data. HftBacktest replays the recorded book; it does not model your market impact. |
| Failure checks and strategy ideas | [Freqtrade](https://github.com/freqtrade/freqtrade), [pysystemtrade](https://github.com/pst-group/pysystemtrade), [Machine Learning for Trading](https://github.com/stefan-jansen/machine-learning-for-trading) | Borrow Freqtrade’s [lookahead-analysis approach](https://www.freqtrade.io/en/stable/lookahead-analysis/), not its crypto engine. Use Carver’s futures rules and Jansen’s case studies as sources of explicit, testable hypotheses, not evidence that a strategy will work here. |
| Pine indicators | [everget’s Pine scripts](https://github.com/everget/tradingview-pinescript-indicators), [PineTS](https://github.com/LuxAlgo/PineTS) | Inspect Pine formulas or run supported scripts outside TradingView when required. With native TradingView available, neither is needed for the first parity check. |

**Adoption test:** Name the experiment a tool enables, run it on the same frozen inputs as a local baseline, and keep it only if it adds useful evidence or solves a measured bottleneck. Check licenses and data rights before distributing a dependency or publishing results.

## Worked example: TradingView parity for TD9

Port only the rules in [`td9.py`](../../quant_research/td9.py) to native [Pine v6](https://www.tradingview.com/pine-script-docs/concepts/strategies/): nine qualifying comparisons with the adjusted close four bars back, with equality breaking the count. This is Setup, not the full Sequential Countdown. The spike does not implement or run the Pine port.

Use standard daily or weekly candles and the native Strategy Report. [Deep Backtesting](https://www.tradingview.com/support/solutions/43000666265-how-deep-backtesting-works/) is available on **Premium and higher**; other plans can use the chart-loaded history. Where the plan permits, [chart CSV](https://www.tradingview.com/support/solutions/43000537255-how-to-export-chart-data/) includes indicator plots and [Strategy Report CSV](https://www.tradingview.com/support/solutions/43000613680-how-can-i-export-strategy-data/) exports the List of Trades separately. Use these as manual comparison references. Membership [does not provide a market-data or indicator API](https://www.tradingview.com/support/solutions/43000474413-i-need-access-to-your-api-in-order-to-get-data-or-indicator-values/); don’t add session scraping or make TradingView the bulk backtest data source.

### Validation sequence

Freeze the strategy settings for parity; do not retune them across platforms.

1. Compare one fixed-share setup on **STX daily**, then the frozen **QQQ and SPY weekly 100% buy / 10% trim** variant. Match the listing, regular session, available warm-up, and date range. Include the [holiday-shortened-week case](../../tests/test_td9.py#L10) and verify a nine-count triggers only once.
2. Compare **setup dates and directions first**. Calculate only on confirmed bars. Match the [dividend-adjustment convention](https://www.tradingview.com/support/solutions/43000590597-how-to-adjust-data-for-dividends/) for the signal; do not assume a dividend-adjusted chart also supplies the raw opens the Python replay uses for fills.
3. Then compare **fill date, side, whole-share quantity, and price** where the inputs match. Leave Pine’s same-close fill option off so a close-confirmed market order goes to the next open. Weekly fills should land on the first actual session. Compare P&L only after accounting for sizing, dividends, and fees; the local ratio rule sizes buys at the execution open, so an order sized at Pine’s signal close can legitimately differ on a gap.

**Pass criterion:** With matching inputs, setup dates and scheduled next-open fill dates agree. Explain actual fill, size, price, and equity differences with a specific data or emulator assumption before relying on the comparison. Keep raw chart downloads and account details out of `pages/`.
