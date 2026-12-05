# strategy-backtesting

An offline quantitative experimentation platform. Freeze market data and a dated universe, replay a strategy with explicit execution assumptions, and inspect its fills, coverage, and benchmark-relative results.

TD9 Setup is the first implemented strategy. The current workflow covers daily and weekly US stocks and ETFs, both as single-ticker backtests and as independent per-security screens. It does not simulate pooled capital or route live orders.

## Research pages

The [research index](pages/index.html) links to the [S&P 500 TD9 report](pages/research/sp500-td9/index.html) and its per-ticker CSV. To preview the site, run `python3 -m http.server --bind 127.0.0.1 --directory pages 8000` and open `http://127.0.0.1:8000/`.

GitHub Pages is not enabled. If you publish this research later, deploy only the `pages/` directory and check the site’s visibility first.

## Engineering spikes

- [QQQ transfer backtest](docs/spikes/qqq-backtest.md) reports forecast quality, actual simulated fills, costs and buy-and-hold returns for both horizons.
- [Hourly and daily candle prediction](docs/spikes/market-state.md) compares market-conditioned LightGBM and logistic forecasts with a simpler model for the probability of leaving a neutral band.
- [Quant experimentation platform](docs/spikes/quant-experimentation.md) — experiment design, reusable GitHub projects, and a worked TradingView validation plan.
- [Weekly stock ranking with LightGBM](docs/spikes/multi-indicator-ranking.md) — proposed architecture for testing TD9, RSI, and Altair indicators across historical constituents.

## Run locally

Requires Python 3.10+. Run these commands from the repository root:

```sh
# Skip fetch if data/QQQ.csv and data/SPY.csv already exist.
python3 -m strategy_backtesting fetch QQQ SPY --start 2014-10-01 --end 2026-12-03
python3 -m strategy_backtesting optimize QQQ SPY

# Backtest one sizing pair and emit metrics and fills as JSON.
python3 -m strategy_backtesting run QQQ SPY --period weekly --start 2023-01-03 \
  --end 2026-12-03 --buy-pct 100 --sell-pct 10 --json

# Daily fixed-size variant, with price history to warm up the count.
python3 -m strategy_backtesting fetch STX --start 2026-07-01 --end 2026-12-02
python3 -m strategy_backtesting run STX --period daily --fixed-shares 100 \
  --start 2026-09-03 --end 2026-12-02
```

`fetch` uses the public Yahoo Finance chart endpoint and writes one untracked CSV per ticker. To work offline or use another provider, supply `data/{TICKER}.csv` with `day,open,close,adjusted_close,dividend`; dates must be unique and increasing. The dividend column is optional and uses cash per share on the ex-date. Supply warmup bars before the requested start. Reports show the actual date span used rather than assuming that the provider covers the entire request.

The count compares each adjusted close with the close four periods back. Nine consecutive lower closes signal a buy; nine higher closes signal a sell. Equal closes break the streak. Orders use the next period's first session open, not the close that confirmed the signal. The fixed strategy enters only when flat and exits fully. The ratio strategy buys a fraction of affordable shares on each buy signal and trims a fraction of held shares on each sell signal; it can add to an existing position without borrowing.

Defaults: $100,000 per ticker, $1 per filled order, and $0.01 adverse slippage per share. Fills and equity use the input open/close prices and explicit dividends; the benchmark uses the adjusted close series. Sharpe and alpha use 252 sessions and a 0% risk-free rate. Alpha and beta are relative to passive ownership of the same ticker. Market data revisions, corporate actions, and broker execution rules can produce results different from Moomoo.

The weekly optimizer searches 25 buy/sell pairs, maximizing the lower of the two tickers' training Calmar ratios on QQQ and SPY. It freezes the winner before running the later holdout from cash. Change the split with `optimize --help`; the default trains April 2015–December 2022 and holds out January 2023–December 2026. The previously tested 100% buy / 10% sell pair is a backtest setting, not a risk recommendation.

## Screen a dated universe

Supply a roster CSV with `security_id,symbol,price_symbol`. `price_symbol` is optional; use it when the price filename uses a different ticker (for example `084670702,BRK.B,BRK-B`). Use one row per security, not per issuer. Use a trusted US-session CSV with a `day` column to check prices across the full available horizon (a complete SPY price CSV also works if it covers every tested date).

```sh
snapshot=$(python3 -m strategy_backtesting snapshot --roster data/roster.csv \
  --as-of 2026-12-02 --universe-source "dated constituent export" \
  --price-source "authorized historical export" --calendar data/sessions.csv \
  --data-dir data/prices --end 2026-12-02)
python3 -m strategy_backtesting batch "$snapshot" --output-dir data/reports/weekly \
  --period weekly --buy-pct 100 --sell-pct 10
```

`snapshot` prints the path to the frozen input. `batch` has no network access and writes `report.html`, `metrics.csv`, `coverage.csv`, `fills.csv` and `manifest.json` into a new directory. Each roster member starts flat with its own capital and its first usable bar. Late listings run on their shorter histories; early last bars are flagged. Missing, invalid or incomplete inputs stay in the report, with blank metrics for unscored names. With `--allow-gaps`, replays break the TD9 count across missing sessions, skip partial initial weeks and never invent a fill. Returns spanning missing marks are excluded from Sharpe, alpha and beta; drawdown uses only observed marks.

Reports benchmark against buy-and-hold of the same security on the same available history. Replaying current constituents back through time is a survivorship-biased screen, not a point-in-time index backtest or a shared-cash portfolio. Use prices and ex-date dividends expressed on a consistent split basis. Do not supply total-return-adjusted execution prices together with cash dividends.

## Moomoo Algo

Paste a script from `moomoo/` into a new **Python code strategy**. The platform supplies the API names; these files are not standalone Python programs.

| Script | Signal | Backtest trigger |
|---|---|---|
| `td9_fixed.py` | Daily, 100 shares | Once per new **1D** candle |
| `td9_weekly_ratios.py` | Weekly, tunable buy/sell percentages | Once per new **1W** candle |

For the hourly or fixed weekly variant, change both `BarType.K_DAY` occurrences in `td9_fixed.py` to `BarType.K_60M` or `BarType.K_WEEK`, respectively, and set the corresponding **1h** or **1W** trigger. To replay a completed weekly fixed signal with daily execution, use `K_WEEK` and the **1D** trigger. Both scripts read the completed bar via `select=2`. Keep the ratio variant on **1W**; a faster trigger can act on the same weekly signal more than once.

Use **Backtest**, not **Live Trade**. Compare the available history in Moomoo's run view with the dates requested before treating a result as an inception-to-date test.

```sh
python3 -m unittest discover -s tests
```