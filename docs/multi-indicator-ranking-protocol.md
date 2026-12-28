# Weekly stock ranking with LightGBM: frozen protocol

**Question.** Do Altair's trend, breadth and market indicators improve weekly stock selection inside the S&P 500 beyond TD9 and RSI, and is the resulting ranking worth trading after costs? This runs the [design](spikes/multi-indicator-ranking.md) published earlier. Every feature, model setting, sample, cost, statistic and verdict below was fixed on December 28, 2026, before any model was fitted or any return of these rankings was computed.

## What was known before the run

- Studies of machine-learned rankings among large US stocks find little left after 2008–2010. A tree and neural-network ensemble on S&P 500 members lost money after costs in 2010–2015 ([Krauss, Do and Huck 2017](https://www.econstor.eu/bitstream/10419/130166/1/856307327.pdf)), and one-month machine-learned alpha net of costs has been about zero since 2004 ([Blitz et al. 2023](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4474637)). Our expectation is a mean weekly rank correlation of 0.01–0.03 and no net edge.
- This repository has already used 2015–2026 for other rankings of the same stocks: monthly [momentum and low-volatility books](spikes/sp500-factor-tilts.md) trailed SPY, weekly [12–1 momentum picks](spikes/weekly-indicators.md) had a mean rank correlation of 0.018 in 2022–2026, and [TD9 rules](spikes/td9-scan.md) trailed an equal-weight hold. No model in this protocol has been fitted, but the holdout is not untouched for its ingredients.

The test statistic is therefore the rank correlation of whole weekly cross-sections, which about 620 holdout weeks can measure far more precisely than a portfolio's return.

## Decisions fixed before measuring outcomes

- **Inputs.** `prices.parquet` and `members.parquet` of the public [`snapshot-2026-12` release](https://github.com/Johnbrick123/sp500-data/releases/tag/snapshot-2026-12) of the S&P 500 archive: daily adjusted closes and dated historical rosters, delisted members included, through November 30, 2026. Earlier studies pinned a later build that is no longer downloadable; this one keeps its address. SHA-256: `d078a56d7b1c36ebe5119023adc65dbce778eabf29304529607d8be417e6b395` (prices) and `d36206ec1565084529e4fd49021bdde403766699ad937d33746877a149975c10` (members). Yahoo Finance daily closes of ^GSPC, ^VIX, ^VIX3M, ^IRX and ^TNX, and adjusted closes of HYG and IEF, from January 1988 or their first bar, frozen to CSVs whose hashes go into the results.
- **Sessions.** The dates on which ^GSPC has a bar and at least 100 archive stocks have a price. A stock's close is valid when its adjusted close is positive and the row is a real trade: not marked `carried-patch` by the archive, not reported with zero volume, and not an unchanged close on less than 1% of the median volume of the stock's previous 20 rows. The last rule drops the flat quotes a halted stock leaves behind: Silicon Valley Bank shows $106.04 on 4 to 2,404 shares after its failure in March 2023 and next trades at $0.40. A missing volume does not disqualify a row, because the archive has almost none before 1996.
- **Clock.** Decide at the close of the last session of each calendar week (Monday to Friday). Trade at the close of the next session, the first of the following week, because half of the members' opening prices are missing before 2000. Hold to the first close of the week after.
- **Eligibility.** The members on the last roster dated on or before the decision, with a valid close on the decision session and at least 253 valid closes in the 260 sessions ending there. "Bars" below are a stock's own valid closes; a missing session is skipped, not filled.
- **Label.** The stock's adjusted-close return from the trade close to the next week's trade close. A stock without a valid close at the exit uses its first valid close in the 60 sessions after it, the price at which a halted stock could next be sold, or else its last valid close before the exit, which is the deal price in nearly every takeover. A stock without a valid close at the entry has no label and is left out of training and of the rank correlation; if a book selects it, that slot stays in cash. The model learns the label's percentile rank within the week: (average rank − ½) ÷ count − ½.
- **Ticker features.** All from adjusted closes, at the decision close.
  - *TD9 and RSI* (`td9rsi`): the signed daily and weekly TD9 counts (consecutive closes above, positive, or below, negative, the close four bars earlier; equality resets to zero; the count runs past nine), where a week's bar is the stock's last bar in that calendar week and the week just ending is included; flags for a count of exactly +9 or −9 on that bar for each period; RSI(2) and RSI(14) with Wilder smoothing, an exponential average of weight 1 ÷ n started at the stock's first change since 1988.
  - *Trend and risk* (added in `ticker`): the close ÷ the mean of its last 200 bars − 1; the close 21 bars earlier ÷ the close 252 bars earlier − 1; the close ÷ the close 252 bars earlier − 1; the close ÷ the highest of the last 252 bars − 1; the standard deviation of the last 20 daily log returns; and that volatility ÷ its mean over the last 252 bars. A feature without its full history is missing.
- **Market features** (added in `full`), the same number for every stock in a week: VIX; VIX ÷ VIX3M; VIX² minus the annualized 21-session realized variance of ^GSPC, in squared percentage points; HYG ÷ IEF relative to its 50-session average; the 10-year minus the 13-week Treasury yield; the share of eligible members above their 20-session average; the shares whose daily count first reached −9 and +9 that session. They cannot rank stocks by themselves; they matter only if they change how the ticker features work.
- **Feature form.** Trend-and-risk features enter as within-week percentile ranks, with the label's formula. A market series is carried forward at most five sessions. TD9 counts, flags, RSI and the market features enter as levels. Missing values stay missing. The design's Fear & Greed index and index-specific volatility are left out: no free history covers the training years.
- **Models.** LightGBM 4.6.0 regression with squared error on the ranked label: `learning_rate` 0.05, `bagging_fraction` 0.5 with `bagging_freq` 1, `feature_fraction` 0.5, `lambda_l2` 5, `deterministic`, no early stopping, `seed` as below. Each model is refitted once a year before the year's first decision, on every labelled stock-week decided since January 1990 whose label was known before the session of that decision. A label is known when its exit price is, or 60 sessions after the exit when the last valid close stands in for it; because the labels of a week are ranked together, they count as known only when all of them are.
- **Arms.**
  - `mom`: the rank of the 252-to-21-session return, no model.
  - `td9rsi`, `ticker`, `full`: LightGBM on the nested feature sets.
  
  Every arm scores the same eligible stocks. A stock missing the momentum value takes the median rank. Ties go to the alphabetically first ticker.
- **Samples.** Development predicts decisions from January 2000 whose exit session is in 2014 or earlier; it reads no price after 2014. Holdout predicts decisions from January 2015 whose exit session is on or before November 30, 2026. The one week that crosses from 2014 into 2015 is scored in neither.
- **Settings chosen on development only.** For each feature set separately, the grid is leaves {4, 8, 16} × trees {50, 150, 400} × minimum rows per leaf {500, 5000}: 18 settings, seed 0. The setting with the highest mean weekly rank correlation over 2000–2014 is frozen in `frozen.json`. Predictions for both samples then average the within-week score ranks of five seeds (0–4). The holdout stage refuses to run without the frozen file, and runs once.
- **Books.** Long only. At each decision hold the ⌈N ÷ 10⌉ best-scored eligible stocks in equal weight. The [portfolio engine](../backtest/) replays each arm from one account: every position is re-sized at the next session's close, 5 bp of traded value per side, fractional shares and dividends inside the adjusted close. A stock without a valid close keeps its position until the first weekly trade session that has one, and a stock whose prices end for good is sold at its last close. `ew` holds every eligible stock the same way.
- **Low-turnover books**, reported beside the main ones: a held stock is kept while it is eligible and its rank is at most ⌈0.3 N⌉, the best-scored stocks not held fill the free places up to ⌈N ÷ 10⌉, and all are re-sized to equal weight.

## Tests

On the holdout. The rank correlation (IC) is Spearman's, between scores and labels within a week. Intervals and one-sided p-values (the share of draws at or below zero) come from 10,000 circular block-bootstrap draws with 13-week blocks and seed 41, on the weekly series named below. The weekly active return is the book's net return from one weekly trade close to the next minus that of `ew`; its information ratio is mean ÷ standard deviation × √52. Holm's method adjusts the three p-values.

| Test | Statistic | Question |
|---|---|---|
| H1 | mean weekly IC of `full` minus `td9rsi` | Do the added indicators improve the ranking? |
| H2 | mean weekly IC of `full` minus `ticker` | Does market context add to the ticker's own indicators? |
| H3 | information ratio of `full`'s net return over `ew` | Is the ranking worth trading? |

- **The indicators help rank stocks** if H1's adjusted p-value is below 0.05.
- **Market context helps** if H2's is.
- **The ranking is tradable** if H3's is, and the information ratio stays positive at 10 bp a side and with every trade one session later, measured between those later trades.

Anything else is reported as not shown. Nothing is retuned after the holdout.

## Descriptive, not verdicts

- Each arm's mean IC with its interval, `ticker` minus `td9rsi`, `full` minus `mom`, and mean IC by calendar year, on both samples.
- CAGR, volatility, Sharpe over the T-bill, maximum drawdown, turnover and information ratio against `ew` and against SPY for every book, at 0, 5 and 10 bp, main and low-turnover.
- Mean label, and mean return over the eligible average, by score decile for every arm.
- The share of split gain by feature in the holdout models.
- The development grid, and how much the chosen setting's IC falls from development to holdout.
- Coverage: eligible stocks, missing entry marks, and exits at a later or a last close, by year.

## Execution and proof

1. `experiments/multi_indicator_ranking/study.py` and `test_study.py`. Tests cover the TD9 counts against `quant_research.td9`, features and scores unchanged by later prices, the label's sessions across a holiday, membership as of the decision, training rows ending before the first decision of the predicted year, missing exits, the hold-until-30% rule and the bootstrap.
2. `development`, then `holdout`, each once, from the frozen files. A second implementation, written from this protocol without reading the study's code, recomputes the features, labels and the `mom` arm before the holdout runs.
3. The result is published whatever it is. Any deviation is listed in the article.

This file was first committed, then clarified once after the second implementation and a code review, still before any model was fitted. The clarifications are the adjusted closes of HYG and IEF, the start of the RSI average, when a label counts as known, and how the late book is measured.
