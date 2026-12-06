# Do pullbacks improve weekly stock selection?

**Keep 12–1 momentum as the baseline.** Among historical S&P 500 constituents, picking recent pullbacks from the strongest momentum names lagged plain momentum by **9.60 basis points per week** in the locked 2022–2026 sample. The paired 95% interval (−25.55 to +5.20 bp) includes zero, so this does not establish that pullbacks hurt. The challenger also turned over more and failed the advancement rule.

## What the comparison found

Every figure compares equal-weight selections on the same weeks. Differences are the pullback-within-momentum rule minus plain momentum. These are adjusted-close marks, not realized trades. [Download weekly results and coverage (CSV)](../../pages/research/weekly-indicators/weekly.csv).

| Measure | Development: 2010–2021 | Locked evaluation: 2022–2026 |
|---|---:|---:|
| Paired weeks with complete selected marks | 580 / 624 | 248 / 255 |
| Mean weekly gross difference | +3.68 bp | −9.60 bp |
| Paired 95% block interval | −1.87 to +9.92 bp | −25.55 to +5.20 bp |
| Difference with unresolved marks set to −100% | +5.60 bp | −10.71 bp |
| Gross difference on the weeks with turnover data | +3.58 bp | −8.66 bp |
| Difference after 2.5 bp per side of target turnover | +1.54 bp | −10.74 bp |
| Difference after 5 bp per side of target turnover | −0.49 bp | −12.83 bp |

On the 248 paired final weeks, plain momentum averaged **34.36 bp** and the challenger **24.76 bp** gross. Mean final target-weight turnover was **26.44%** for momentum, **109.51%** for the challenger and **171.14%** for ranking on pullbacks alone; a full switch counts as 200% (a sale and a purchase). That is why the development advantage disappeared at 5 bp per side. Measured turnover is the change in target weights, ignoring drift in held weights. The cost figures do not include real fills, market impact or spread estimates.

| Final decision year | Paired weeks | Gross difference per week |
|---|---:|---:|
| 2022 | 48 / 52 | −2.60 bp |
| 2023 | 52 / 52 | +12.41 bp |
| 2024 | 50 / 52 | −11.88 bp |
| 2025 | 51 / 52 | −27.75 bp |
| 2026 through November 20 | 47 / 47 | −18.99 bp |

## What the indicators added

- **12–1 momentum was the more useful ranking baseline in the locked sample.** Its mean weekly Spearman correlation with forward returns was +0.0184, versus +0.0013 for the five-session pullback score on the same observed labels. Against equal weight, momentum averaged +12.78 bp/week on the 219 final weeks with every eligible outcome observed, but −2.18 bp on the corresponding 525 development weeks. These are descriptive comparisons and do not establish portfolio alpha.
- **The pullback score did not improve selection inside the momentum leaders.** Its mean within-cohort rank correlation changed from +0.0135 in development to −0.0079 in the locked sample. It may distinguish different market episodes, but the fixed rule did not carry across periods. The report does not identify why prices fell or test alternate windows after seeing the result.
- **Nothing advances to execution.** Final paired coverage cleared the 95% gate; the interval, the missing-mark scenario and the 5 bp cost comparison did not support advancing the challenger. The next test would need a fresh sample or a separately motivated indicator with timestamped inputs, not another search over these weeks.

## How the study worked

The [frozen protocol](../weekly-indicators-protocol.md) specifies one primary comparison and was committed before the archive run. Each week used the last historical roster snapshot available by the final observed SPY session close. The common universe required 253 consecutive usable adjusted closes. Plain momentum ranked the ratio of the closes 21 and 252 sessions back. The challenger ranked the negative trailing five-session return among the top momentum quintile. All arms selected the same top-decile count; ties used the provider ticker label. Neither rule was fitted. [Prior 2–12 momentum construction](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor.html) · [Short-term reversal research](https://www.newyorkfed.org/research/staff_reports/sr513.html).

Forward returns run from the first session **close** of the next week to the first close of the week after it. The last mark was November 30, 2026. Holidays shift the marks; missing or vendor-marked no-trade bars never become prices. Decisions were fixed before those marks entered the calculation. 4,000 paired circular 13-week bootstrap draws use weeks, not individual securities, as observations. The 2022–2026 window was set aside for this question in a retrospective archive, not a prospective experiment.

The final weeks averaged 501.16 eligible names from rosters averaging 503.16. There were 40 unresolved labels among eligible names; four were selected by momentum and five by the challenger. Seven weeks had at least one unresolved selection in the paired comparison. The primary estimate leaves those weeks out but counts them in coverage; the −100% scenario preserves their original selection weights. That scenario is not a bound on the difference. The revised historical [release](https://github.com/Johnbrick123/sp500-data/releases/tag/data) uses vendor ticker aliases and lacks guaranteed stable identifiers, point-in-time data vintages and complete terminal proceeds for this study. The analysis does not simulate a shared cash book or claim trading returns.

## Reproduce

Use Python 3.13 and the existing pinned research dependencies. `--source` must point to the same three archived files as the [candle study](market-state.md#reproduce-the-spike); the command rejects a hash mismatch. The public upstream release rolls forward and may not match the archived bytes.

```sh
uv run --no-project --python 3.13 \
  --with-requirements experiments/market_state/requirements.txt \
  python -m experiments.weekly_indicators.study \
  --source data/sp500-source --output data/weekly-indicators

uv run --no-project --python 3.13 \
  --with-requirements experiments/market_state/requirements.txt \
  python -m unittest discover -s experiments/weekly_indicators
```

The command writes `weekly.csv` and `summary.json`. The CSV has one row per week; returns are decimals, and blank marks are unavailable. The three return columns refer to their respective selections, `paired_delta` is the primary difference, and `delta_loss_scenario` uses the missing-mark sensitivity. The two `delta_at_…bp_per_side` columns are cost diagnostics, not portfolio P&L.
