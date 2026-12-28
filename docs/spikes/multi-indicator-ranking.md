# Do more indicators improve weekly stock ranking?

**Not provably, and not enough to trade.** A LightGBM model given TD9, RSI, trend, risk, breadth and market indicators ranked S&P 500 stocks slightly better than chance in 2015–2026: its scores had a mean weekly rank correlation of 0.020 with the next week's returns (95% interval 0.008 to 0.033). A model with TD9 and RSI alone had 0.009. The gap between them missed the test (p = 0.052, or 0.15 after adjusting for three tests). Buying the model's top tenth each week compounded at 12.7% a year after costs, against 11.3% for holding every member equally and 13.3% for SPY, and its lead over the equal-weight members was not distinguishable from zero. The rules were fixed before any model was fitted ([protocol](../multi-indicator-ranking-protocol.md)).

![Left: mean weekly rank correlation of momentum and three nested models with 95% intervals, in 2000–2014 and 2015–2026. Right: each top-tenth book divided by the equal-weight members, 2015–2026, after costs.](../../pages/research/multi-indicator-ranking/ranking.png)

## The answer

Every test is on decisions from January 2015 to November 2026, 621 weeks. The rank correlation (IC) compares a week's scores with the returns that followed: 0 is no information, 1 a perfect ranking. Intervals come from 10,000 block-bootstrap draws.

| Test | Statistic | Value | 95% interval | p | Holm p | Verdict |
|---|---|---:|---:|---:|---:|---|
| Do the added indicators improve on TD9 and RSI? | IC, all indicators minus TD9 and RSI | 0.012 | −0.002 to 0.027 | 0.052 | 0.15 | Not shown |
| Does market context add to the stock's own indicators? | IC, all indicators minus stock indicators | 0.005 | −0.002 to 0.011 | 0.072 | 0.15 | Not shown |
| Is the ranking worth trading? | Information ratio over equal weight, net | 0.19 | −0.32 to 0.70 | 0.24 | 0.24 | Not shown |

- **The ranking carries some information.** The full model's IC was positive in 9 of 12 years, and its interval excludes zero. That interval was a descriptive figure in the protocol, not one of the three tests. The IC fell by a third from 0.031 in 2000–2014, the years used to choose the model's settings.
- **Costs take most of it.** Before costs the top tenth beat the equal-weight members with an information ratio of 0.53 (0.02 to 1.05). The book trades its capital 68 times a year, so 5 basis points a side costs about 3.4% a year. At 10 basis points, or trading one session later, it fell behind the equal-weight members.
- **TD9 adds little.** Its counts and flags supplied 5% of the full model's split gain, and RSI 11%. The TD9-and-RSI book had the worst result, 8.0% a year with a 50% drawdown.
- **Trading less helped, but that is a lead and not a result.** Keeping a stock until it leaves the top 30% halved turnover and raised growth to 14.7% a year. It was not a test, and its information ratio of 0.38 still has an interval that includes zero (−0.08 to 0.83).

## How well each model ranked

[Download the summary](../../pages/research/multi-indicator-ranking/ic_summary.csv) · [by year](../../pages/research/multi-indicator-ranking/ic_yearly.csv)

| Ranking | IC 2000–2014 | IC 2015–2026 | 95% interval, 2015–2026 |
|---|---:|---:|---:|
| 12–1 momentum, no model | 0.016 | 0.012 | −0.003 to 0.028 |
| TD9 and RSI | 0.009 | 0.009 | −0.001 to 0.019 |
| Plus trend and risk | 0.029 | 0.016 | 0.005 to 0.027 |
| Plus market context | 0.031 | 0.020 | 0.008 to 0.033 |

The full model did not clearly beat plain momentum either: the difference was 0.008, with an interval from −0.004 to 0.021.

The full model sorted stocks in roughly the right order. Its bottom tenth trailed the average stock by 10 basis points a week and its top tenth led by 10, before costs. About half of that spread is in the stocks to avoid, which a long-only book cannot short. [Download every decile (CSV)](../../pages/research/multi-indicator-ranking/deciles.csv)

Market indicators supplied 52% of the full model's split gain, although they are the same for every stock in a week and cannot rank stocks by themselves. The model used them heavily; the second test could not show that this helped. [Download the gains (CSV)](../../pages/research/multi-indicator-ranking/importance.csv)

## The books

January 5, 2015 to November 30, 2026, after 5 basis points a side. [Download every book, cost and sample (CSV)](../../pages/research/multi-indicator-ranking/metrics.csv)

| Book | CAGR | Sharpe | Max drawdown | Turnover a year | Information ratio over equal weight (95% interval) |
|---|---:|---:|---:|---:|---:|
| SPY | 13.3% | 0.68 | 34% | | |
| Equal-weight members | 11.3% | 0.56 | 40% | 1.5× | |
| Momentum | 12.2% | 0.53 | 36% | 16× | 0.11 (−0.36 to 0.62) |
| TD9 and RSI | 8.0% | 0.37 | 50% | 85× | −0.29 (−0.92 to 0.33) |
| Plus trend and risk | 10.7% | 0.48 | 38% | 68× | −0.01 (−0.43 to 0.43) |
| Plus market context | 12.7% | 0.55 | 38% | 68× | 0.19 (−0.32 to 0.70) |
| Plus market context, low turnover | 14.7% | 0.63 | 37% | 37× | 0.38 (−0.08 to 0.83) |

No book had a better Sharpe ratio than SPY. In 2000–2014 the full model's book had an information ratio of 0.61 with an interval above zero, so a study that stopped at the years used to choose its settings would have called it tradable.

## How the study worked

- **Data.** The public [`snapshot-2026-12`](https://github.com/Johnbrick123/sp500-data/releases/tag/snapshot-2026-12) release of the S&P 500 archive, with the members of each date and delisted stocks included, and Yahoo Finance series for the market indicators. At least 98.6% of members were eligible in every year.
- **Clock.** Decide at a week's last close, trade at the next session's close, hold for a week. The earlier design traded at the open, but many opening prices are missing before 2010.
- **Models.** LightGBM predicts each stock's percentile rank for the coming week. It is refitted every January on all earlier weeks since 1990 whose outcomes were already known. Eighteen settings per feature set were compared on 2000–2014 only, and the best was frozen before the 2015–2026 run. [Download the grid (CSV)](../../pages/research/multi-indicator-ranking/grid.csv)
- **Halted stocks.** The archive repeats a halted stock's last price. Silicon Valley Bank shows $106.04 for days after its failure and next traded at $0.40. Such rows are dropped, and a stock without a price at the exit is sold at its next real trade within 60 sessions, or else at its last price, which is usually the deal price of a takeover.
- **Checks.** A second implementation, written from the protocol, matched every label and trade date before the models ran. It then refitted the models on its own data and reproduced the full model's IC (0.0206 against 0.0204) and information ratio (0.20 against 0.19). A code review before the first fit found and fixed two ways in which a late exit price could have reached the training labels.
- **What changed from the design.** Fear & Greed and index-specific volatility were left out because no free history covers the training years.

## Reproduce

Use Python 3.13. On macOS, LightGBM also needs the OpenMP runtime (`brew install libomp`). Each stage runs once and refuses to overwrite its result.

```sh
gh release download snapshot-2026-12 -R Johnbrick123/sp500-data -D data/sp500-snapshot-2026-12
run="uv run --no-project --python 3.13 --with-requirements experiments/multi_indicator_ranking/requirements.txt python"
$run -m experiments.multi_indicator_ranking.study development --archive data/sp500-snapshot-2026-12 --fetch
$run -m experiments.multi_indicator_ranking.study holdout --archive data/sp500-snapshot-2026-12
$run -m unittest experiments.multi_indicator_ranking.test_study
```

Results go to `data/multi-indicator-ranking/`. Settings, input hashes and tests are in [`summary.json`](../../pages/research/multi-indicator-ranking/summary.json), and coverage by year is in [`coverage.csv`](../../pages/research/multi-indicator-ranking/coverage.csv). Yahoo revises its history, so compare the hashes before comparing numbers.

## Coverage and limits

- **The holdout was not fresh for every ingredient.** This repository had already scored [momentum](sp500-factor-tilts.md) and [TD9](td9-scan.md) on the same years. No model had been fitted on them.
- **Large US stocks and prices only.** There are no fundamentals, analyst data or small stocks, where published machine-learning results are stronger.
- **Flat costs.** 5 basis points a side ignores market impact, and the result depends on this figure.
- **Equal weights.** Holding stocks equally cost about two points a year against SPY in these years, and every book here carries that handicap.
- **The low-turnover book needs new data.** These years can no longer test it.

## Sources

- [Krauss, Do and Huck (2017)](https://www.econstor.eu/bitstream/10419/130166/1/856307327.pdf), machine learning on S&P 500 stocks; [Blitz et al. (2023)](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4474637), the horizon of machine-learned alpha
- [LightGBM parameters](https://lightgbm.readthedocs.io/en/stable/Parameters.html); [Altair indicator definitions](https://altairworld.com/indicators)
- S&P 500 archive, [`snapshot-2026-12`](https://github.com/Johnbrick123/sp500-data/releases/tag/snapshot-2026-12); Yahoo Finance daily series
- This repository: [weekly selection](weekly-indicators.md), [factor tilts](sp500-factor-tilts.md), [TD9 scan](td9-scan.md), [macro indicators](macro-regime.md)
