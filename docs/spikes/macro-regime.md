# Which MarketMemo macro indicators help time SPY and QQQ?

**None of them gave a timing edge that held up after 2020. A simple credit-spread rule picked before 2020 doubled the Sharpe edge over buy-and-hold for 2005–2019, then fell behind buy-and-hold in 2020–2026. Combining all 47 macro, sentiment, breadth and technical features in a model did worse than that rule before 2020.** The [MarketMemo post](https://themarketmemo.com/posts/tou-zi-mei-gu-he-90488403) lists 20 MacroMicro charts without testing them. This study rebuilds them from free, point-in-time sources and tests them as weekly long-or-cash signals for SPY and QQQ, trading at the next open with 2 bp per side.

## Result

Selection used 2005–2019 walk-forward predictions only. The 2020–Dec 4, 2026 holdout was scored once, after the configuration was frozen. Sharpe is net of costs and in excess of the Fed funds rate. Cash earns the Fed funds rate.

| Strategy | SPY Sharpe 2005–19 | SPY max DD 2005–19 | SPY Sharpe 2020–26 | SPY max DD 2020–26 | QQQ Sharpe 2005–19 | QQQ Sharpe 2020–26 |
|---|---:|---:|---:|---:|---:|---:|
| Buy and hold | 0.49 | −55.4% | 0.64 | −32.1% | 0.64 | 0.70 |
| **Credit rule (frozen)** | **0.77** | −31.2% | 0.42 | −33.6% | **0.91** | 0.51 |
| Growth-trend rule | 0.75 | −20.2% | 0.44 | −32.1% | 0.84 | 0.65 |
| 10-month SMA | 0.41 | −21.5% | 0.72 | −14.5% | 0.57 | 0.74 |
| Logistic, all 47 features | 0.32 | −43.8% | 0.86 | −18.9% | 0.44 | 1.15 |
| LightGBM, all 47 features | 0.31 | −52.2% | 0.74 | −32.1% | 0.49 | 0.40 |

![Growth of $1 for buy-and-hold, the frozen credit rule, the 10-month SMA and the all-feature logistic model. The dashed line marks the start of the holdout.](../../pages/research/macro-regime/macro-equity.png)

The search tried 39 configurations: four rules fixed in advance, logistic and LightGBM variants, 4- and 13-week labels, two exposure maps, and forward selection over feature groups. The objective was the mean of the SPY and QQQ Sharpe ratios for 2005–2019, with average exposure of at least 50%. The **credit rule** won: hold cash when the Moody's Baa–10-year spread has widened by more than 0.5 percentage points over 13 weeks, otherwise hold the index. It scored 0.84 against 0.55 for the best learned model. Its deflated Sharpe ratio was 0.995. That figure tests the rule's Sharpe against zero after accounting for the 39 trials. It does not test the rule against buy-and-hold. [All trials](../../pages/research/macro-regime/macro-trials.csv) · [Performance by period](../../pages/research/macro-regime/macro-performance.csv)

The all-feature logistic model led the holdout on both tickers. Before 2020 it had the worst Sharpe ratio and an AUC of 0.42, worse than a coin flip. A model that changes from worst to best between periods is responding to a change in regime. It is not an edge to pick after seeing the holdout.

## Why the credit rule failed after 2020

The rule exits after spreads have already widened. In 2008, spreads widened for months before the low, so going to cash on September 15, 2008 avoided most of the decline. The holdout's sell-offs moved faster:

- **2020.** The rule exited on March 16, 2020, near the low, and returned on June 8, after most of the rebound.
- **2022.** The bear market was driven by interest rates. Spreads widened only briefly, so the rule made three one-week exits, starting February 28, March 14 and July 11, and held through most of the decline.
- **2025.** The tariff sell-off triggered a one-week exit on April 14, again close to the low.

The growth-trend rule and the VIX > 30 rule failed the same way. They work as crash detectors when stress builds slowly. When markets recover in a V shape, they sell near the low.

## Which factors carry information

Information coefficients (ICs) are Spearman rank correlations with the forward 4- or 13-week excess return. Confidence intervals use a 13-week circular block bootstrap, because overlapping labels make naive t-statistics too narrow. A result counts as robust when it has the same sign in both periods, its interval excludes zero, and it holds in both tickers.

| Group | 13w IC 2005–19 | 13w IC 2020–26 | Robust | What it means |
|---|---:|---:|---|---|
| Volatility (VIX, VIX/VIX3M) | +0.18 | +0.33 | Yes, both horizons | High fear comes before higher returns |
| Inflation and rates (CPI, PPI, curve) | −0.11 | −0.32 | Yes at 13 weeks | High inflation comes before lower returns |
| Technical (52-week drawdown, RSI, TD setup) | −0.19 | −0.08 | Drawdown and RSI only | Index returns mean-revert over 4–13 weeks |
| Labor | +0.04 | +0.36 | No | Holdout only |
| Credit (Baa spread level) | −0.03 | +0.30 | No | Holdout only |
| Activity, housing, breadth, sector, sentiment | within ±0.15 | flips sign | No | No stable signal |

Two principles run through the evidence:

1. **Stress levels predict returns contrarily, but threshold rules on the same indicators only cut drawdowns.** A high VIX, a deep 52-week drawdown and a wide Baa spread each came before *higher* average returns. The rules that go to cash on spread widening, VIX > 30, a copper/gold drop or an oil/gold drop reduced maximum drawdown before 2020 from −54% to between −21% and −28%. Their returns over the following 26 weeks were lower than average, though. Their value came from avoiding drawdowns, and they cost return as soon as recoveries became fast.
2. **Inflation was the one macro group that predicted returns in both periods.** CPI and PPI growth had 13-week ICs of −0.31 and −0.27 on SPY before 2020, and −0.43 and −0.37 after. They kept the same sign in only 40–67% of years, so the signal reflects a few inflation regimes (2008, 2021–23) rather than a dependable year-by-year timer. A CPI > 4% cash rule was the only filter to beat buy-and-hold in both periods, on four episodes before 2020 and three after. That rule was not fixed in advance, so treat it as a lead to test, not a result.

Inside LightGBM, technical features had the largest SHAP share at 18.7%, followed by inflation at 16.2% and activity at 14.0%. Volatility had only 5.1% despite the strongest univariate IC, because the drawdown and realized-volatility features already capture it. In the ablations, a logistic model using any single group beat the all-feature logistic model before 2020: breadth alone scored 0.68 and activity alone 0.61, against 0.38 for all features. Adding more indicators mostly added noise. [Group ICs](../../pages/research/macro-regime/macro-group-ic-summary.csv) · [Feature ICs](../../pages/research/macro-regime/macro-feature-ic-summary.csv) · [SHAP by group](../../pages/research/macro-regime/macro-shap-group.csv) · [Ablations](../../pages/research/macro-regime/macro-ablations.csv)

### The article's indicators as single rules

| Indicator and trigger | Episodes before / after 2020 | Filter Sharpe 2005–19 | Filter Sharpe 2020–26 | Verdict |
|---|---:|---:|---:|---|
| Baa spread +0.5pp in 13 weeks | 5 / 4 | 0.82 | 0.46 | Drawdown hedge before 2020 only |
| Copper/gold 13-week change < −10% | 15 / 6 | 0.81 | 0.47 | Drawdown hedge before 2020 only |
| Oil/gold 13-week change < −10% | 18 / 7 | 0.83 | 0.50 | Drawdown hedge before 2020 only |
| VIX > 30 | 5 / 5 | 0.65 | 0.35 | Sells near lows |
| Unemployment above its 12-month mean | 4 / 2 | 0.79 | 0.02 | Failed after 2020 |
| Sahm rule ≥ 0.5 | 1 / 2 | 0.76 | 0.41 | Too few episodes |
| Sector breadth ≤ 20% (washout) | 6 / 3 | 0.61 | 0.42 | No edge |
| VIX/VIX3M > 1 (backwardation) | 19 / 7 | 0.55 | 0.49 | No edge |
| T10Y3M < 0 (curve inverted) | 3 / 2 | 0.47 | 0.33 | No edge |
| COT net/open interest z < −2 | 5 / 3 | 0.47 | 0.64 | No edge |
| Permits year over year < −10% | 3 / 3 | 0.68 | 0.53 | No edge |

Buy-and-hold averaged 0.57 for 2005–2019 and 0.67 for 2020–2026 across the two tickers. Each figure is the mean Sharpe ratio over SPY and QQQ for a long-or-cash filter that is in cash while the trigger is active. A new episode needs 13 weeks without a trigger. [Rule filters](../../pages/research/macro-regime/macro-rule-filters.csv) · [Event studies with bootstrap intervals](../../pages/research/macro-regime/macro-event-summary.csv)

## Data

The data gate in `experiments/macro_regime/gate.py` checks and updates 55 sources. Fifty-four are cached and one, AAII, is unavailable. Each source declares how fresh it should be. The gate fails only when a required source is down or stale: SPY, QQQ, Baa–10y, VIX, Fed funds, T10Y3M, unemployment or initial claims.

- **Macro.** From the FRED API. Revised monthly and weekly series (unemployment, claims, permits, starts, CPI, PPI, retail sales, industrial production) use ALFRED first-release vintages, so each value enters on its real release date. The 2025 government shutdown delays appear as release lags of up to 130 days. Daily FRED series become available the next business day. Series without vintages use a fixed lag of 7 days for weekly data and 40 days for monthly data.
- **Positioning and sentiment.** CFTC legacy futures-only COT for the E-mini S&P 500 (`13874A`) and E-mini Nasdaq-100 (`209742`), used the Monday after each Tuesday report. Cboe equity put/call. NAAIM exposure.
- **Prices.** Yahoo daily OHLCV for SPY, QQQ, RSP, IWM, HYG, IEF, LQD, TLT, GLD, the 11 sector SPDRs, ^VIX, ^VIX3M, and copper, gold and crude futures.
- **Gaps.** FRED serves only about three years of the ICE BofA high-yield spread, so it starts in December 2023 and the Baa–10y spread is the long credit series. Cboe's free put/call history ends on October 4, 2019, so the feature is masked after it goes stale. NAAIM's free table is three months behind its members' feed and starts in 2024. AAII refuses anonymous downloads. ISM PMI is not free, so industrial production stands in for it. Breadth is measured across the 11 sector ETFs because constituent-level history is not free. The `sentiment` group therefore has almost no holdout data.

The cache is in `data/training/macro_regime/`, which git ignores. Each series is a CSV of `date,value,available`. Updates refetch an overlap window: 10 days for daily, 6 weeks for weekly and 6 months for monthly data. They append only new dates. When a source reports a different value for a date already stored, the change goes to `revisions.csv` and the first value seen stays. As the cache grows, it therefore records what was knowable on each date. When a dividend or split changes an adjusted price inside the overlap, the gate rewrites that ticker's full history.

## Method

- **Features.** 47 weekly features at the Friday close, in ten groups that follow the post's chart categories: credit, labor, housing, activity, inflation and rates, volatility, sentiment, breadth, sector and ticker technicals. Macro values come from the latest observation available by that close.
- **Label and fills.** The forward 20-session log return from the next open, minus cash. Trades fill at the next session's open at 2 bp per side.
- **Walk-forward.** Expanding window, refit every January from 2005 with at least five years of training data. The four label weeks before each test year are dropped. Feature groups need eight years of coverage in a fold before a learned model uses them.
- **Calibration.** Fitted inside each fold on the last three training years: isotonic with at least 150 rows, otherwise Platt. On SPY before 2020, it cut the best learned model's Brier score from 0.283 to 0.236 and its expected calibration error (ECE) from 0.236 to 0.157. AUC did not improve, so calibration improved the probabilities without improving the ranking.
- **Frozen configuration.** `experiments/macro_regime/models/frozen.json` records the parameters, objective, trial count, deflated Sharpe ratio and code commit.

## Reproduce

```sh
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r experiments/macro_regime/requirements.txt
export FRED_API_KEY=...   # free key from fred.stlouisfed.org, or put FRED_API_KEY=... in .env
.venv/bin/python -m experiments.macro_regime.gate update     # backfill, then forward-append
.venv/bin/python -m experiments.macro_regime.gate probe      # connectivity and freshness gate
.venv/bin/python -m experiments.macro_regime.run --tickers SPY QQQ
.venv/bin/python -m experiments.macro_regime.tune
.venv/bin/python -m experiments.macro_regime.run --config experiments/macro_regime/models/frozen.json \
  --tickers SPY QQQ --out data/macro-regime/results/frozen
.venv/bin/python -m experiments.macro_regime.factors
.venv/bin/python -m experiments.macro_regime.report
.venv/bin/python -m unittest discover -s experiments/macro_regime
```

The data runs through December 4, 2026. A new download will add later rows and may differ where vendors have restated history.
