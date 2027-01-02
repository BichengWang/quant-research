# quant-research

Reproducible quantitative research on US stocks and ETFs. Studies freeze their market data and universe, replay a strategy with explicit execution assumptions, and publish the results with the files needed to check them. The repo also holds the backtest engine they share.

## Studies

The [research index](https://bichengwang.github.io/quant-research/) publishes every study with its figures and result files.

| Study | Status | Finding | Source | Code |
|---|---|---|---|---|
| [Which AI portfolio on Autopilot did best?](https://bichengwang.github.io/quant-research/research/autopilot-portfolios/) | Result | GPT, narrowly and not provably. From March to December 2026 the GPT portfolio returned 21.5% after fees with a 9.8% drawdown, against 18.8% for Grok, 18.6% for Claude, 5.8% for DeepSeek and 7.5% for SPY. No gap between two models and no edge over SPY was significant, and only 31 of the 101 portfolios with a full year beat SPY in 2026. | [`autopilot-portfolios.md`](docs/spikes/autopilot-portfolios.md) | [`experiments/autopilot_portfolios/`](experiments/autopilot_portfolios/) |
| [Do more indicators improve weekly stock ranking?](https://bichengwang.github.io/quant-research/research/multi-indicator-ranking/) | Result | Not provably. A LightGBM model with TD9, RSI, trend, risk, breadth and market indicators had a mean weekly rank correlation of 0.020 with S&P 500 members' returns in 2015–2026, against 0.009 for TD9 and RSI alone; the gap missed the test (Holm p = 0.15). After costs its top tenth compounded at 12.7% against SPY's 13.3%, and its lead over the equal-weight members was not significant. | [`multi-indicator-ranking.md`](docs/spikes/multi-indicator-ranking.md) | [`experiments/multi_indicator_ranking/`](experiments/multi_indicator_ranking/) |
| [Does bitcoin's 50-day trend rule work on other coins?](https://bichengwang.github.io/quant-research/research/crypto-trend/) | Result | Not shown. On the 20 most traded coins of each month besides bitcoin and ether, delisted ones included, the rule had a net Sharpe of 0.52 in August 2018 – November 2026, with an interval including zero, against 1.15 on bitcoin. It lost far less than holding those coins, but added nothing to the bitcoin rule. | [`crypto-trend.md`](docs/spikes/crypto-trend.md) | [`experiments/crypto_trend/`](experiments/crypto_trend/) |
| [Do published stock-market strategies work after their papers?](https://bichengwang.github.io/quant-research/research/stock-strategies/) | Result | No. Four rules scored only after their papers' samples, after costs, all failed. Momentum within the S&P 500 scaled to 12% volatility had a Sharpe of 0.36 in 2012–2026 (0.13 unscaled), not separable from zero. A 2× S&P 500 fund held above the index's 200-day average compounded at 13.8% after 2015 against SPY's 13.9%, with a lower Sharpe. Opportunistic insider buying is too rare in S&P 500 stocks to trade (0.12), and the dividend-month premium lost to its costs (−0.36). | [`stock-strategies.md`](docs/spikes/stock-strategies.md) | [`experiments/stock_strategies/`](experiments/stock_strategies/) |
| [Which newer strategies still work out of sample?](https://bichengwang.github.io/quant-research/research/new-strategies/) | Result | One of six. Each rule was scored only on data its paper did not use or on new instruments, after costs. Holding ether above its 50-day average had a Sharpe of 0.96 in December 2017 – November 2026 against 0.50 for holding ether. IEF over each month's last three sessions had 0.73 since 2019 while holding IEF lost money, and missed the multiple-testing bar by one bootstrap draw. 60/40 rebalancing front-running (0.11 after its 2023 sample end), IBS and RSI(2) on sector ETFs (below holding the sectors) and S&P 500 daytime reversals (−0.02) failed. | [`new-strategies.md`](docs/spikes/new-strategies.md) | [`experiments/new_strategies/`](experiments/new_strategies/) |
| [Do momentum and low-volatility tilts beat the S&P 500?](https://bichengwang.github.io/quant-research/research/sp500-factor-tilts/) | Result | No. Six monthly long-only books of the 50 or 100 S&P 500 members with the strongest momentum, the lowest volatility or both, picked from each date's members and replayed from one account after costs, all fell short of SPY on 2015–2026: SPY compounded at 13.2%, the 50-stock momentum book at 12.4% with 30% more volatility, the others at 9.0–11.4%. None passed on 1970–2014 either. Picking from today's constituents only would have put momentum ahead of SPY. | [`sp500-factor-tilts.md`](docs/spikes/sp500-factor-tilts.md) | [`experiments/factor_tilts/`](experiments/factor_tilts/) |
| [What does trading the TradingAgents forecasts return?](https://bichengwang.github.io/quant-research/research/forecast-evaluation/) | Result | 6.7% after costs from June to December 2026 with 5.5% volatility and a Sharpe ratio of 2.0 (95% range −0.5 to 4.3), while SPY lost 3.4%. Not yet clearly more than luck. The strategy, fixed in advance, sizes each position by its forecast's expected return. Alpha against SPY has a t-statistic of 1.4, and shorts made all of the profit. It reruns daily for the [Evaluation page](https://altairworld.com/evaluation), and a [monthly report](https://bichengwang.github.io/quant-research/research/forecast-evaluation/monthly/) is added on the 1st. | [`forecast-evaluation.md`](docs/spikes/forecast-evaluation.md) | [`experiments/forecast_evaluation/`](experiments/forecast_evaluation/) |
| [Which TradingAgents model picks stocks best?](https://bichengwang.github.io/quant-research/research/altair-tradingagents/) | Result | Claude's book led, but no lab's book is significant. Each lab traded as its frontier model with at most 5% per stock; Claude's book beat the covered stocks by 15.7% from July to December against 5.0% for Gemini and 1.9% for GPT, with every information-ratio interval including zero. The calls themselves carried information, and on 522 shared calls Claude and GPT tied. An independent share-and-cash replay matches every book. | [`altair-tradingagents.md`](docs/spikes/altair-tradingagents.md) | [`experiments/altair_tradingagents/`](experiments/altair_tradingagents/) |
| [Which indicators mark a good time to buy or to sell?](https://bichengwang.github.io/quant-research/research/index-timing/) | Result | None reliably. Closing below the 200-day average marked larger swings, not lower returns: leaving the market there cut the deepest S&P 500 loss from 55% to 20% and the yearly return from 11.1% to 9.5%. A few stress readings led above-average returns, mostly not once each episode counts once. | [`index-timing.md`](docs/spikes/index-timing.md) | [`experiments/index_timing/`](experiments/index_timing/) |
| [Is RSI(2) still the best Wilder RSI lookback for stress readings?](https://bichengwang.github.io/quant-research/research/rsi-lookback/) | Result | Yes, for one shared setting. RSI(7) led on 2008–2018, but its gain on 2019–2026 was not robust on the S&P 500 and Nasdaq-100. | [`rsi-lookback.md`](docs/spikes/rsi-lookback.md) | [`experiments/index_timing/`](experiments/index_timing/) |
| [Which MarketMemo macro indicators help time SPY and QQQ?](https://bichengwang.github.io/quant-research/research/macro-regime/) | Result | None held up after 2020. A credit-spread rule frozen on 2005–2019 data trailed buy-and-hold in 2020–2026, and the all-feature models lost to it before 2020. | [`macro-regime.md`](docs/spikes/macro-regime.md) | [`experiments/macro_regime/`](experiments/macro_regime/) |
| [Does TD9 beat buy-and-hold on S&P 500 stocks?](https://bichengwang.github.io/quant-research/research/sp500-td9/) | Result | Not for most. The variant with the highest median Sharpe beat the same stock's buy-and-hold in 77 of 503 cases. | [`sp500-td9.md`](docs/spikes/sp500-td9.md) | [`quant_research/`](quant_research/) |
| [Can an optimizer find a TD9 rule that beats buy-and-hold?](https://bichengwang.github.io/quant-research/research/sp500-td9-optimizer/) | Result | No. Once the search could also re-size a plain stock position on a schedule, the best TD9 rule led the best signal-free rule by 0.008 in training Sortino and trailed it on unseen stocks and on 2019–2026. | [`sp500-td9-optimizer.md`](docs/spikes/sp500-td9-optimizer.md) | [`optimizer/`](optimizer/) |
| [Does a 9-bar TD9 trade beat buy-and-hold on S&P 500 stocks?](https://bichengwang.github.io/quant-research/research/sp500-td9-timed/) | Result | No. Long, short and long-short rules that hold 9 bars after each setup all had median CAGRs far below buy-and-hold; levering them toward a beta of 1.0, at most 3× and 5% borrowing, did not close the gap. Weekly buy setups led the next 9 weeks by 2.56 points on average in a survivor-biased roster. | [`sp500-td9-timed.md`](docs/spikes/sp500-td9-timed.md) | [`experiments/td9_timed/`](experiments/td9_timed/) |
| [Is there a stable TD9 rule across tickers?](https://bichengwang.github.io/quant-research/research/td9-scan/) | Result | No. None of 162 rules on 26 ETFs and point-in-time S&P 500 members passed all five 1995–2014 stability tests; the plain rules and the two closest to stable all trailed an equal-weight hold on 2015–2026. A ticker's edge before 2015 did not predict it afterwards, and dropping delisted stocks more than doubled the weekly buy setup's apparent edge. A pre-registered check of that setup on 1928–1994 data found no significant edge either. | [`td9-scan.md`](docs/spikes/td9-scan.md) | [`experiments/td9_scan/`](experiments/td9_scan/) |
| [Do the candle models transfer to QQQ?](https://bichengwang.github.io/quant-research/research/qqq-backtest/) | Result | Neither the hourly nor the daily model produced a positive full-period return at a 5 bp round-trip cost. | [`qqq-backtest.md`](docs/spikes/qqq-backtest.md) | [`experiments/market_state/`](experiments/market_state/) |
| [Can market context predict the next candle?](https://bichengwang.github.io/quant-research/research/market-state/) | Result | An hourly model of whether SPY's next candle leaves its neutral band improved three-class log loss. A learned direction did not beat historical sign frequencies. | [`market-state.md`](docs/spikes/market-state.md) | [`experiments/market_state/`](experiments/market_state/) |
| [Do pullbacks improve weekly stock selection?](https://bichengwang.github.io/quant-research/research/weekly-indicators/) | Result | Ranking pullbacks within momentum leaders lagged plain momentum by 9.60 bp per week in the locked sample; the interval included zero. | [`weekly-indicators.md`](docs/spikes/weekly-indicators.md) | [`experiments/weekly_indicators/`](experiments/weekly_indicators/) |
| [Can published daily strategies reach a Sharpe ratio of 2?](https://bichengwang.github.io/quant-research/research/sharpe-scan/) | Result | No. Eight published rules and a fixed mix of them all stayed below 2 after costs in 2015–2026. Bitcoin's 50-day trend rule came closest at 1.35; the mix fell from 1.30 before 2015 to 0.65. | [`sharpe-scan.md`](docs/spikes/sharpe-scan.md) | [`experiments/sharpe_scan/`](experiments/sharpe_scan/) |
| [Do the original Turtle rules still work on ETFs?](https://bichengwang.github.io/quant-research/research/turtle/) | Result | No. After costs, System 1 and System 2 had Sharpe ratios of 0.25 and 0.27 on 23 ETFs in 2008–2026, with intervals including zero; SPY had 0.55. At the rules' 1% risk per unit, both accounts lost more than 99.9% from their 2015 peaks. | [`turtle.md`](docs/spikes/turtle.md) | [`experiments/turtle/`](experiments/turtle/) |
| [Can an optimizer fix the Turtle rules?](https://bichengwang.github.io/quant-research/research/turtle-optimizer/) | Result | It fixed the leverage, not the edge. Searching eight Turtle parameters on 2008–2018 picked a slow long-only 59/56 breakout at 0.3% risk (training Sharpe 0.56, SPY 0.42); on 2019–2026 it fell to 0.18 against SPY's 0.73. | [`turtle-optimizer.md`](docs/spikes/turtle-optimizer.md) | [`optimizer/turtle.py`](optimizer/turtle.py) |
| [Which trading indicators still work after 2015?](https://bichengwang.github.io/quant-research/research/indicator-evidence/) | Review | Few, by little. Holding US stocks had a Sharpe of 0.77 in 2015–2026; momentum, profitability, quality and low beta kept 0.2–0.4 before costs. Value, size, reversal, chart rules, calendar effects and market timing failed; published anomalies lost about 60% of their return. | [`indicator-evidence.md`](docs/spikes/indicator-evidence.md) | [`experiments/indicator_review/`](experiments/indicator_review/) |
| [Quantitative experimentation platform](https://bichengwang.github.io/quant-research/research/quant-experimentation/) | Design | The experiment loop this repo follows, a shortlist of external tools, and a TradingView parity plan for TD9. | [`quant-experimentation.md`](docs/spikes/quant-experimentation.md) | — |

## Layout

Every study uses one slug in the same places:

| Path | Contents |
|---|---|
| `docs/spikes/<slug>.md` | The article: question, result, method, and how to reproduce it |
| `docs/<slug>-protocol.md` | A pre-registered protocol, for studies that fix their rules before the run |
| `pages/research/<slug>/` | The published page, generated from the article, with its reports, figures and result files |
| [`experiments/<study>/`](experiments/) | Self-contained study code with its own pinned `requirements.txt` and its tests beside it |
| [`quant_research/`](quant_research/) | The standard-library backtest engine, the standard HTML report and the CLI that studies share |
| [`backtest/`](backtest/) | The shared-capital portfolio engine: price panels, target-weight strategies and the replay |
| [`optimizer/`](optimizer/) | Parameter searches over engine strategies: shared universe and split, search spaces, objectives and run reports |
| [`tests/<package>/`](tests/) | Tests for the shared packages: `quant_research`, `backtest`, `optimizer` and the published `pages` |
| [`scripts/`](scripts/) | Site tooling, such as the article renderer |
| [`moomoo/`](moomoo/) | Broker-specific strategy scripts |

To add or edit a study, write `docs/spikes/<slug>.md`, run `uv run scripts/build_spike_pages.py`, and commit the generated HTML. For a new study, also link it from [`pages/index.html`](pages/index.html) and the table above. To preview, run `python3 -m http.server --bind 127.0.0.1 --directory pages 8000` and open `http://127.0.0.1:8000/`. GitHub Actions deploys only `pages/` from `main`; raw market data and vendor exports stay out of it.

### Standard reports

[`quant_research/report.py`](quant_research/report.py) renders every generated HTML report the same way: a summary, an "On this page" list, sections of tables, downloads, and a closing "Columns" section that defines each column once. Every column carries its definition, which also shows as a tooltip on its header; shared statistics such as CAGR, Sharpe, Sortino, alpha, beta and drawdown use one wording everywhere. `batch` writes one per screen, and each `optimizer timed` or `optimizer turtle` run writes `report.html` beside its CSV files. Re-render a run's report for the site with `python3 -m optimizer report <run-dir> --output pages/research/<slug>/<run>/report.html --site-root ../../../`, which links the site's stylesheet and index.

### Tests

```sh
uv run --no-project --python 3.13 --with-requirements optimizer/requirements.txt \
  --with-requirements backtest/requirements.txt python -m unittest discover -s tests -t .
python3 -m unittest discover -s experiments/<study>   # each study's own tests, with its requirements
```

The package tests need NumPy and Optuna, pandas, SciPy and Matplotlib for the Turtle search, and exchange_calendars, arch, skfolio and VectorBT for the portfolio engine; `uv` installs the pinned versions from `optimizer/requirements.txt` and `backtest/requirements.txt` into a throwaway environment. CI runs the same command on every pull request. Use Python 3.13: pandas 2.3.3 crashes in `bdate_range` on Python 3.15.

## Backtest engine

[`quant_research/`](quant_research/) is a standard-library engine and CLI. TD9 Setup is the first implemented strategy. The current workflow covers daily and weekly US stocks and ETFs, both as single-ticker backtests and as independent per-security screens. It does not simulate pooled capital or route live orders; [`backtest/`](#portfolio-backtests) does the pooled-capital replay.

### Run locally

Requires Python 3.10+. Run these commands from the repository root:

```sh
# Skip fetch if data/QQQ.csv and data/SPY.csv already exist.
python3 -m quant_research fetch QQQ SPY --start 2014-10-01 --end 2026-12-03
python3 -m optimizer pairs QQQ SPY

# Backtest one sizing pair and emit metrics and fills as JSON.
python3 -m quant_research run QQQ SPY --period weekly --start 2023-01-03 \
  --end 2026-12-03 --buy-pct 100 --sell-pct 10 --json

# Daily fixed-size variant, with price history to warm up the count.
python3 -m quant_research fetch STX --start 2026-07-01 --end 2026-12-02
python3 -m quant_research run STX --period daily --fixed-shares 100 \
  --start 2026-09-03 --end 2026-12-02
```

`fetch` uses the public Yahoo Finance chart endpoint and writes one untracked CSV per ticker. To work offline or use another provider, supply `data/{TICKER}.csv` with `day,open,close,adjusted_close,dividend`; dates must be unique and increasing. The dividend column is optional and uses cash per share on the ex-date. Supply warmup bars before the requested start. Reports show the actual date span used rather than assuming that the provider covers the entire request.

The count compares each adjusted close with the close four periods back. Nine consecutive lower closes signal a buy; nine higher closes signal a sell. Equal closes break the streak. Orders use the next period's first session open, not the close that confirmed the signal. The fixed strategy enters only when flat and exits fully. The ratio strategy buys a fraction of affordable shares on each buy signal and trims a fraction of held shares on each sell signal; it can add to an existing position without borrowing.

Defaults: $100,000 per ticker, $1 per filled order, and $0.01 adverse slippage per share. Fills and equity use the input open/close prices and explicit dividends; the benchmark uses the adjusted close series. Sharpe and alpha use 252 sessions and a 0% risk-free rate. Alpha and beta are relative to passive ownership of the same ticker. Market data revisions, corporate actions, and broker execution rules can produce results different from Moomoo.

`python3 -m optimizer pairs` searches 25 weekly buy/sell pairs, maximizing the lower of the two tickers' training Calmar ratios on QQQ and SPY. It freezes the winner before running the later holdout from cash. Change the split with `pairs --help`; the default trains April 2015–December 2022 and holds out January 2023–December 2026. The previously tested 100% buy / 10% sell pair is a backtest setting, not a risk recommendation.

### Screen a dated universe

Supply a roster CSV with `security_id,symbol,price_symbol`. `price_symbol` is optional; use it when the price filename uses a different ticker (for example `084670702,BRK.B,BRK-B`). Use one row per security, not per issuer. Use a trusted US-session CSV with a `day` column to check prices across the full available horizon (a complete SPY price CSV also works if it covers every tested date).

```sh
snapshot=$(python3 -m quant_research snapshot --roster data/roster.csv \
  --as-of 2026-12-02 --universe-source "dated constituent export" \
  --price-source "authorized historical export" --calendar data/sessions.csv \
  --data-dir data/prices --end 2026-12-02)
python3 -m quant_research batch "$snapshot" --output-dir data/reports/weekly \
  --period weekly --buy-pct 100 --sell-pct 10
```

`snapshot` prints the path to the frozen input. `batch` has no network access and writes `report.html`, `metrics.csv`, `coverage.csv`, `fills.csv` and `manifest.json` into a new directory. Each roster member starts flat with its own capital and its first usable bar. Late listings run on their shorter histories; early last bars are flagged. Missing, invalid or incomplete inputs stay in the report, with blank metrics for unscored names. With `--allow-gaps`, replays break the TD9 count across missing sessions, skip partial initial weeks and never invent a fill. Returns spanning missing marks are excluded from Sharpe, alpha and beta; drawdown uses only observed marks.

Add `--hold N` to `run` or `batch` to replace ratio sizing with a timed rule: after each setup, hold `--on-buy-pct` or `--on-sell-pct` of equity for N bars, then return to `--base-pct` (default 0). Negative percentages are shorts, which pay dividends and are not charged borrow fees. Exposures above 100% borrow the difference, which accrues `--borrow-apr` (default 0) per calendar day. A position that loses the account's equity stops that replay with an error. For example, `--hold 9 --on-buy-pct 100 --on-sell-pct -100` goes long for 9 bars after buy setups and short for 9 bars after sell setups. Add `--rebalance-weeks W` to also re-size the position to its current exposure every W weeks, so it does not drift with the price.

Reports benchmark against buy-and-hold of the same security on the same available history. Replaying current constituents back through time is a survivorship-biased screen, not a point-in-time index backtest or a shared-cash portfolio. Use prices and ex-date dividends expressed on a consistent split basis. Do not supply total-return-adjusted execution prices together with cash dividends.

## Portfolio backtests

[`backtest/`](backtest/) replays many securities from one account. A strategy turns a price panel into dated target weights; the engine trades them at the next open with the same fill rules as `quant_research`, so a one-security replay reproduces `quant_research.engine.simulate` fill for fill (`tests/backtest/test_engine.py` checks it, TD9 included). Install its pins with `pip install -r backtest/requirements.txt`.

```python
from datetime import date

from backtest.data import Panel, fetch
from backtest.engine import Execution, run
from backtest.strategies import CrossSectionalMomentum

symbols = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "GLD"]
fetch(symbols, date(2005, 1, 1), date(2026, 12, 4), "data")    # skips files that already exist
panel = Panel.from_csv("data", symbols)                           # or Panel.from_snapshot(snapshot)
weights = CrossSectionalMomentum(lookback=252, skip=21, top=3).weights(panel)
result = run(panel, weights, Execution(fee=1.0, slippage=0.01, fee_bps=1), start="2008-01-02", benchmark="SPY")
result.summary()   # CAGR, Sharpe, Sortino, drawdown, alpha, beta, turnover, exposure
```

- **Panel** ([`data.py`](backtest/data.py)): open, close, adjusted close and dividends as session × symbol frames, NaN where a symbol has no bar. It loads a frozen `quant_research snapshot`, `data/{SYMBOL}.csv` files or bars, and checks bars against a session calendar; `nyse_sessions` uses [exchange_calendars](https://github.com/gerrymanoim/exchange_calendars)' XNYS calendar.
- **Weights**: a row dated at a session's close trades at the next open; NaN rows keep the holdings. Weights are fractions of equity at that open: negative weights short, and weights above 1 in total borrow. Each decision re-sizes every tradable position; `band` skips positions already within that distance of their target.
- **Execution** ([`engine.py`](backtest/engine.py)): `quant_research`'s capital, $ per order, $ per share slippage and margin rate, plus `fee_bps`, `slippage_bps`, a short borrow fee, interest on cash, and fractional shares. Dividends go to overnight holders on the ex-date and shorts pay them. A symbol without a bar keeps its last close and cannot trade; after its last bar the position closes at that close, less slippage. An account whose equity reaches zero stops and reports the session in `wiped_out`.
- **Strategies** ([`strategies.py`](backtest/strategies.py)): buy-and-hold, fixed weights, Faber's trend filter, time-series momentum (Moskowitz, Ooi and Pedersen), cross-sectional and dual momentum, inverse volatility, a volatility-target overlay for any strategy, and the repository's TD9 timed rule as equal sleeves. `Optimized(estimator)` refits any [skfolio](https://github.com/skfolio/skfolio) optimizer (hierarchical risk parity, mean-risk, risk budgeting, nested clusters and more) on a trailing window at each decision. Rebalances decide at the last session of each day, week, month, quarter or year.
- **Sweeps** ([`sweep.py`](backtest/sweep.py)): `grid(CrossSectionalMomentum, lookback=[63, 126, 252], top=[1, 2, 3])` builds every combination and `sweep(panel, strategies)` replays them across processes, returning the sessions × settings return frame the checks below take and one summary row per setting. One replay of 500 stocks over 5,000 sessions takes about 0.4 s.
- **Cross-check** ([`crosscheck.py`](backtest/crosscheck.py)): `vectorbt_replay(panel, weights, execution)` trades the same weights in [VectorBT](https://github.com/polakowo/vectorbt) and `compare(result, portfolio)` reports the largest gap between the equity curves. With fractional shares, no costs and no dividends they match to 1e-14 on 8 ETFs over 2008–2026; with $1 per order, 1¢ per share, 1 bp and whole shares they stay within 0.7%, because VectorBT rounds the change in shares rather than the target and sizes before fees. VectorBT pays no dividends or interest. Its Commons Clause license only matters for software sold on top of it.

### Check the edge

[`validation.py`](backtest/validation.py) asks whether a result survives the search that found it. Each check takes daily returns: one series, or a sessions × configurations frame of every setting tried.

| Check | Question | Source |
|---|---|---|
| `lookahead(strategy, panel)` | Does any decision change when the panel ends at that day? | Freqtrade's [lookahead analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/) |
| `probabilistic_sharpe`, `min_track_record` | How likely is the true Sharpe above a benchmark, given skew and fat tails, and how many sessions would make it so? | Bailey and López de Prado (2012) |
| `deflated_sharpe` | Does the best Sharpe beat the best of N unskilled trials? | Bailey and López de Prado (2014) |
| `pbo(returns)` | How often does the best in-sample configuration land in the bottom half out of sample? | CSCV, Bailey et al. (2017) |
| `cpcv(returns)`, `walk_forward(returns, ...)` | What does picking the best training configuration earn on purged, embargoed test folds? | [skfolio](https://github.com/skfolio/skfolio)'s `CombinatorialPurgedCV` and `WalkForward` |
| `spa(benchmark, returns)` | Does any configuration beat the benchmark after the search? | Hansen's SPA test from [arch](https://github.com/bashtage/arch) |
| `sharpe_interval(returns)` | What range of Sharpe ratios fits these returns? | Stationary bootstrap from arch |

The lookahead check compares every decision before each cutoff and, on the cutoff itself, the decisions both runs make: a truncated panel cannot know whether the week or month continues. `optimizer` takes its deflated Sharpe from here.

### Run an experiment

An experiment file names the data, every strategy with its parameter grid, the costs, a holdout date and the checks; [`backtest/examples/etf_rotation.toml`](backtest/examples/etf_rotation.toml) shows every option.

```sh
uv run --no-project --python 3.13 --with-requirements backtest/requirements.txt \
  python -m backtest run backtest/examples/etf_rotation.toml --output-dir data/experiments/etf-rotation
```

The run downloads missing price files, stops if one setting of any strategy changes a decision on a truncated panel, replays every setting from cash in parallel, picks the best Sharpe before the holdout, runs the checks above on those training sessions, and reports the pick after the holdout. The output directory gets the standard `report.html`, `summary.csv` (every setting, with training and holdout Sharpe), `returns.csv`, the pick's `equity.csv` and `trades.csv`, `validation.json`, `equity.png`, and `manifest.json` with the experiment file's hash, the code revision, each price file's SHA-256 and the library versions.

The example tries 29 settings of 7 allocation rules on 8 ETFs and takes about 10 seconds. With data through 2026-12-04 it picked hierarchical risk parity (training Sharpe 0.89, deflated Sharpe 0.95), which then had a Sharpe of 0.44 from 2020 against SPY's 0.76. The probability of backtest overfitting was 0.52 and the SPA p-value 0.81: no setting beat SPY after the search.

## Tune hyperparameters

[`optimizer/`](optimizer/) holds every tuning job, kept apart from the engine because it needs NumPy and Optuna (`pip install -r optimizer/requirements.txt`). Each subcommand has one module of the same name (`td9.py`, `pairs.py`, `timed.py`); `universe.py` holds the frozen roster and train/holdout split they share, `fast.py` replays ratio sizing with the engine's fill arithmetic in a few hundred microseconds per run (its tests check it against `engine.backtest`), and `timed_report.py` writes the standard report of a `timed` run.

`python3 -m optimizer td9` searches a frozen universe over five hyperparameters: bar period, setup lag (TD9: 4), setup count (TD9: 9), the percent of affordable shares bought on each buy setup, and the percent of held shares sold on each sell setup. Each flag takes a comma-separated list:

```sh
python3 -m optimizer td9 "$snapshot" --output-dir data/reports/td9-tuning \
  --periods daily,weekly --lags 2,3,4,5,6 --counts 7,8,9,10,11,12,13 \
  --buy-pcts 10,20,30,40,50,60,70,80,90,100 --sell-pcts 0,10,20,30,40,50,60,70,80,90,100 \
  --train-end 2018-12-31 --holdout-start 2019-01-02
```

Every setting replays each name from cash over the training window, and settings are ranked by cross-sectional medians of CAGR, Sharpe, alpha, Calmar and the share of names that beat their own buy-and-hold. The winners for each objective, the best sizing for standard TD9 on each period, and the published 100% / 10% baselines are then replayed from cash on the holdout. The output directory has `train_grid.csv` (every setting, training only), `best_by_setup.csv`, `holdout.csv`, `holdout_metrics.csv` (per name) and `manifest.json`.

`python3 -m optimizer timed` searches the 9-bar TD9 strategy as ten parameters: four 0/1 switches (weekly bars, trade buy signals, trade sell signals, re-size on a schedule), two holds in bars (after a buy signal, after a sell signal), the weeks between re-sizings, and three positions as multiples of equity (between trades, during a buy trade, during a sell trade; negative is short, at most `--max-leverage`, default 3). Borrowed cash pays `--borrow-apr` (default 0.05 here). Optuna's TPE sampler proposes each trial; every trial replays a seeded half of the stocks over the training window, and the score is the equal-weight portfolio of those accounts:

```sh
# Highest Sortino with drawdown at most 40%, portfolio beta 0.8-1.2, at most 1% of accounts wiped out.
python3 -m optimizer timed "$snapshot" --output-dir data/reports/td9-timed-sortino --objective constrained \
  --maximize sortino --max-drawdown 0.40 --trials 300 --seed 7
# Weighted: each metric divided by buy-and-hold's, which scores 1; same beta and wipe-out limits.
python3 -m optimizer timed "$snapshot" --output-dir data/reports/td9-timed-weighted --objective weighted \
  --weights cagr=1,sharpe=1,sortino=1,alpha=1,max_drawdown=2,wiped=1
```

The winner is written to `winner.json` before anything else is evaluated. It is then replayed on the other half of the stocks over the training window and on every stock over the holdout, with the next five training settings and the long, short, long-short, step-aside and buy-and-hold baselines (`evaluation.csv`). `trials.csv` logs every trial, `stability.csv` replays the winner with each parameter nudged, and `summary.json` holds the deflated Sharpe ratio, benchmarks and settings.

`python3 -m optimizer turtle` searches the Turtle system from [`experiments/turtle/`](experiments/turtle/) on its 23 frozen ETFs (run `python3 -m experiments.turtle.study --fetch` first). Its eight parameters are the entry breakout, the exit channel as a share of it, System 1's skip-after-winner rule, risk per unit, stop and add distances in N, units per ETF, and whether to short. The original System 1 and System 2 are the first trials. It maximizes a training metric (`--maximize sharpe`, `sortino`, `cagr` or `calmar`) with the training drawdown at most `--max-drawdown` and no account wiped out:

```sh
python3 -m optimizer turtle --output-dir data/turtle-optimizer/sharpe --maximize sharpe --max-drawdown 0.35 \
  --trials 300 --seed 7 --train-end 2018-12-31 --holdout-start 2019-01-02
```

The output has the same files as `timed` (`winner.json`, `trials.csv`, `evaluation.csv`, `stability.csv`, `summary.json`, `report.html`) plus `holdout.png`. With 23 ETFs there is no second half of the universe to check on, so the holdout years carry the check: they are replayed from cash for the winner, the next five training settings, the original systems at 1% and 0.25% risk, SPY and an equal-weight basket.

## Moomoo Algo

Paste a script from `moomoo/` into a new **Python code strategy**. The platform supplies the API names; these files are not standalone Python programs.

| Script | Signal | Backtest trigger |
|---|---|---|
| `td9_fixed.py` | Daily, 100 shares | Once per new **1D** candle |
| `td9_weekly_ratios.py` | Weekly, tunable buy/sell percentages | Once per new **1W** candle |

For the hourly or fixed weekly variant, change both `BarType.K_DAY` occurrences in `td9_fixed.py` to `BarType.K_60M` or `BarType.K_WEEK`, respectively, and set the corresponding **1h** or **1W** trigger. To replay a completed weekly fixed signal with daily execution, use `K_WEEK` and the **1D** trigger. Both scripts read the completed bar via `select=2`. Keep the ratio variant on **1W**; a faster trigger can act on the same weekly signal more than once.

Use **Backtest**, not **Live Trade**. Compare the available history in Moomoo's run view with the dates requested before treating a result as an inception-to-date test.
