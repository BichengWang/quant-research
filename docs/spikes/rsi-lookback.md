# Is RSI(2) still the best Wilder RSI lookback for stress readings?

**Yes. Keep RSI(2) at 10 or lower.** Across Wilder lookbacks of 2, 3, 5, 7 and 14 on the S&P 500, Nasdaq-100 and PHLX Semiconductor indices, RSI(7) led on validation but its holdout gain was not robust to dependence, entry sampling or source choice. Its five-session holdout uplift was positive on SPX and NDX but negative on SOX. A three-market comparison that includes the SOXX ETF with one shared cutoff per lookback also selects RSI(2) ≤ 10. SOXX is the iShares ETF, not the SOX index. The 90 overbought band is unchanged. The decision was made on 2026-11-26 with data through the 2026-11-20 close.

## Method

- Compare Wilder 2, 3, 5, 7 and 14. Wilder averages price-point gains and losses over the first *n* changes and then smooths with weight `1/n`. Every RSI(2) value is checked against the published factor, and the factor's stress flag is checked against the timing read's `oversold` flag. All variants warm from the available history before the first scored session.
- **Fixed comparator:** RSI(2) ≤ 10. **Frequency match:** for each index separately, freeze each alternative's inclusive cutoff between the two training order statistics that give it exactly the same number of stress days as the fixed rule. No thresholds use returns, and no later window is rebalanced. This isolates lookback differences at the same training alert budget; these are not proposed new bands.
- Measure simple price return from close *t* to close *t+h*, for *h* of 5 and 21 sessions. Uplift is the signal-day mean minus the mean of all other days for that rule (including overbought days). Both endpoints must fall within the same window. Use the 21-session support for both horizons, so the stress-day sample is identical. No execution, costs, dividends or profitability test.
- Before opening the final window, nominate the alternative with the highest equal-index average five-session uplift gain on validation. A material upgrade requires at least **+0.20 percentage points** on that average and positive gains on at least two indices in *both* validation and holdout. Neither the average 21-session gain nor the average five-session episode-entry gain may be negative in either window. For confirmation, the holdout five-session paired 95% interval must exclude zero on the upside on at least two indices at *both* block lengths. This is a conservative replacement criterion, not a pooled significance test: the three indices move together.
- **Dependence and regime:** 2,000 paired circular block resamples within each index/window (21 and 63 sessions) preserve overlapping returns and same-day signal pairs within blocks. RSI(2) intervals are for its uplift; alternative intervals are for the change in uplift vs RSI(2). These are individual, not multiple-test-adjusted intervals. Also report separately for the timing read's 200-day hysteresis regimes. For an entry check, bridge gaps of up to five non-signal sessions; take the first session of each episode and drop starts whose forward window would overlap a previously retained start. Entry excess is over all eligible sessions at that horizon, not over non-signal days.

| Window | Close window | Eligible factor signal dates | Sessions per index |
| --- | --- | --- | ---: |
| Train | 1996–2007 | 1996-01-02 to 2007-11-29 | 3,000 |
| Validation | 2008–2018 | 2008-01-02 to 2018-11-28 | 2,748 |
| Holdout | 2019 through 2026-11-20 | 2019-01-02 to 2026-10-22 | 1,963 |

No holdout factor or timing outcomes were inspected until the validation nominee and decision criteria were fixed. Much of this period overlaps the historical studies that shipped RSI(2), so it is a holdout for these lookback comparisons, not prospective evidence for the original rule.

## Factor results

Training cutoffs (rounded; the script uses full precision):

| Index | Fixed RSI(2) | RSI(3) | RSI(5) | RSI(7) | RSI(14) | Stress sessions per variant |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SPX | 10 | 18.91 | 27.59 | 31.92 | 38.84 | 328 |
| NDX | 10 | 18.46 | 27.38 | 31.96 | 38.40 | 298 |
| SOX | 10 | 19.23 | 27.74 | 32.01 | 37.90 | 377 |

Each index cell is **stress sessions / bridged episodes · 5 / 21 session uplift**, in percentage points. The last column is the equal-index mean change in uplift from fixed RSI(2). In training, RSI(2) was ahead of all four alternatives on both equal-index averages; training outcomes did not enter the threshold fit.

| Window | RSI | SPX | NDX | SOX | Mean Δ vs 2 (5 / 21) |
| --- | ---: | --- | --- | --- | ---: |
| Validation | 2 | 278/109 · +0.44 / +1.11 | 281/118 · +0.55 / +0.68 | 287/108 · +0.51 / +0.59 | — |
| | 3 | 275/102 · +0.57 / +1.25 | 271/104 · +0.72 / +0.82 | 290/101 · +0.71 / +0.75 | +0.17 / +0.15 |
| | 5 | 279/82 · +0.81 / +1.75 | 267/85 · +0.81 / +0.86 | 289/84 · +0.84 / +0.84 | +0.32 / +0.36 |
| | **7** | 266/72 · +0.87 / +2.16 | 256/67 · +0.92 / +0.72 | 304/70 · +0.78 / +0.57 | **+0.36 / +0.36** |
| | 14 | 271/51 · +0.73 / +1.69 | 243/42 · +0.79 / −0.08 | 287/46 · +0.28 / −0.90 | +0.10 / −0.55 |
| Holdout | 2 | 187/83 · +0.60 / +0.77 | 178/74 · +0.28 / +0.41 | 179/76 · −0.31 / +0.93 | — |
| | 3 | 173/70 · +0.46 / +0.14 | 172/59 · +0.23 / −0.13 | 177/62 · −0.31 / +0.92 | −0.07 / −0.39 |
| | 5 | 169/58 · +0.69 / +0.17 | 174/47 · +0.50 / −0.07 | 171/50 · +0.18 / +1.02 | +0.27 / −0.33 |
| | **7** | 167/47 · +0.62 / +0.77 | 169/41 · +0.57 / +0.30 | 169/40 · +0.57 / +1.27 | **+0.40 / +0.08** |
| | 14 | 167/29 · +0.25 / +0.84 | 150/29 · +0.94 / +1.22 | 142/27 · +1.06 / +2.11 | +0.56 / +0.69 |

RSI(7) passed validation and the every-session holdout point-estimate bar. But most of its holdout gain came from SOX, where the estimate was sensitive to the block length and to early source differences that moved the training cutoff. On SPX it added just 0.02 points, and an entry was followed by less excess return than with RSI(2). On NDX the 21-session uplift fell. RSI(14) had the largest headline holdout averages but failed the validation bar; promoting it now would select on the holdout.

| Holdout index | 5-session Δ, RSI(7) vs 2 | 95% CI, 21 / 63 session blocks | 5-session Δ within normal / higher-risk regimes | 5-session entry excess (n), RSI(2) → RSI(7) |
| --- | ---: | --- | ---: | --- |
| SPX | +0.02 | [−0.40, +0.47] / [−0.41, +0.47] | +0.14 / −0.39 | +0.59 (83) → +0.12 (47) |
| NDX | +0.29 | [−0.24, +0.85] / [−0.17, +0.78] | +0.05 / +0.78 | −0.18 (74) → −0.02 (41) |
| SOX | +0.88 | [−0.02, +1.86] / [+0.06, +1.74] | +0.33 / +2.27 | +0.07 (76) → −0.18 (40) |

## Timing cells when only the RSI flag changes

Replay the timing rules, including existing volatility inputs, the weekly setup and the first pullback where applicable. Substitute **only** the RSI flag, with the factor's training cutoffs. Compare destination `regime × {0, 1, 2+}` cells with all conditions present, over common 21/63-session support (last eligible date 2026-08-24). For moves, compare the forward means of upgrades against downgrades in the *same* regime and number of other flags (0 or 1); changes when two other flags are already on cannot change the cell.

| Holdout index | Eligible | Flag flips, RSI(7) vs 2 | Cell flips | Strata where upgrades beat downgrades, 21 / 63 sessions |
| --- | ---: | ---: | ---: | ---: |
| SPX | 1,921 | 125 | 89 (4.6%) | 2/4 · 4/4 |
| NDX | 1,921 | 136 | 113 (5.9%) | 2/4 · 3/4 |
| SOX | 1,921 | 165 | 165 (8.6%) | 1/4 · 3/4 |

SPX's apparent 63-session ordering includes risk strata with just 3 vs 6 and 7 vs 5 moved days; the outcomes overlap. There is no stable ordering at 21 sessions, and the 63-session comparison is a sparse timing diagnostic, not fresh evidence for a new count rule. SOX's cells are hypothetical: SOX shows its conditions but has no published outcome table. The study does not extend to individual tickers. Leave the published conditions and outcome tables unchanged.

## Inputs and source checks

Yahoo chart `quote.close` (not adjusted close), requested as daily bars with explicit epoch bounds from 1927-12-30; the loader checks Yahoo's reported granularity and uses exchange-local closes. These are the price indices, not ETFs. All three had identical session calendars from 1996 through the cutoff; earlier closes are warmup only.

| Input | Yahoo coverage start | Closes through 2026-11-20 | Second feed | Holdout same-date closes within 0.02 index points |
| --- | --- | ---: | --- | ---: |
| `^GSPC` | 1927-12-30 | 24,841 | [S&P DJI via FRED SP500](https://fred.stlouisfed.org/series/SP500), 10-year rolling coverage | 1,979/1,984 |
| `^NDX` | 1985-10-01 | 10,366 | [Nasdaq via FRED NASDAQ100](https://fred.stlouisfed.org/series/NASDAQ100) | 1,982/1,984 |
| `^SOX` | 1994-05-04 | 8,194 | [Nasdaq SOX history](https://indexes.nasdaq.com/Index/History/SOX) | 1,983/1,984 |
| `^VIX` | 1990-01-02 | 9,293 | [Cboe via FRED VIXCLS](https://fred.stlouisfed.org/series/VIXCLS) | 1,983/1,986 |
| `^VXN` | 2001-01-23 | 6,497 | [Cboe via FRED VXNCLS](https://fred.stlouisfed.org/series/VXNCLS) | 1,981/1,984 |

The holdout comparison is for closes dated 2019-01-01 through the cutoff, not just the eligible signal days. Earlier discrepancies are material: on common training dates, 36/3,020 NDX and 238/3,004 SOX closes differed by more than 1% from the second feed, and 649/1,734 VXN closes did too. Early Nasdaq SOX history also has values on dates outside the common index calendar. The primary run retains Yahoo to match the published calculations rather than silently mixing closes. As a sensitivity, substitute second-feed closes on matching dates only (keep Yahoo on unmatched dates and preserve each Yahoo calendar), then refit on the same training window. This flips the validation order of 7 vs 5 (+0.31 vs +0.33 points); with RSI(7) still held as the original nominee, the five-session holdout gains become **+0.02 / +0.23 / +0.48** (SPX/NDX/SOX), with all paired intervals crossing zero. The alternate validation leader, RSI(5), also fails the holdout gate. This is a source sensitivity, not another selection round or independent market sample.

## Follow-up: one rule for SPX, NDX and SOXX

Use the [iShares Semiconductor ETF (SOXX)](https://www.ishares.com/us/products/239705/ishares-semiconductor-etf) instead of `^SOX`, and require **one fixed cutoff per lookback for all three instruments**. The ETF currently tracks the NYSE Semiconductor Index, not the PHLX index. Yahoo's split-adjusted `quote.close` excludes dividends; the first close is 2001-07-13. [Nasdaq's SOXX history](https://api.nasdaq.com/api/quote/SOXX/historical?assetclass=etf&fromdate=2016-11-25&todate=2026-11-20&limit=3000) matched 2,510 of 2,511 overlapping closes to within $0.01 from 2016-11-25 onward, including every close around the 2026-11-05 split. The earlier training prices could not be cross-checked against that endpoint.

Use the same validation, final window and upgrade criteria as above. Fit only on 2003–2007, the first full years after a year of ETF warmup: 1,237 eligible sessions per instrument (2003-01-02 through 2007-11-29). Match the **pooled** RSI(2) count (350 / 3,711 sessions); score each instrument separately and weight them equally. The SOXX final-window results were not used in fitting or nomination; the SPX and NDX dates overlap the original study and are not independent confirmation.

| Lookback | Shared stress cutoff | Validation Δ, 5 sessions | Final Δ, 5 / 21 sessions | Final stress days: SPX / NDX / SOXX |
| --- | ---: | ---: | ---: | --- |
| **2** | **10** | — | — | 187 / 178 / 184 |
| 3 | 18.77 | +0.12 | +0.00 / −0.44 | 171 / 174 / 182 |
| 5 | 27.45 | +0.32 | +0.30 / −0.28 | 168 / 174 / 170 |
| 7 | 31.83 | +0.34 | +0.46 / +0.04 | 163 / 167 / 174 |
| 14 | 38.62 | +0.08 | +0.66 / +0.83 | 162 / 153 / 161 |

Δ is the equal-market mean uplift gain over RSI(2), in percentage points. The validation nominee, **RSI(7)**, added **+0.04 / +0.33 / +1.00 pp** at five sessions on SPX / NDX / SOXX in the final window. Both block intervals excluded zero only for SOXX (21 sessions: +0.16 to +1.85 pp; 63 sessions: +0.24 to +1.71 pp). Five-session episode-entry excess fell on SPX (+0.59 to +0.23 pp, 83 → 49 entries) and SOXX (−0.04 to −0.66 pp, 77 → 40 entries). RSI(14) had the highest final-window mean but failed the validation materiality bar; selecting it would tune on the final window. **RSI(2) is the best-supported common setting, not the best lookback for SOXX alone.** Its five-session SOXX uplift was −0.63 pp.

At the same shared cutoff, RSI(7) moved 88 SPX and 115 NDX timing cells out of 1,921 eligible sessions. Upgraded days had better 21-session returns than downgraded days in only two of four strata for each. It also changed 171 SOXX stress counts; the ETF has no published outcome cells. Keep the factor's RSI(2) cutoff and bands, and read the oversold label and cutoff from that factor. No evidence table changes.

## Reproduce

From the repository root:

```sh
python3 -m experiments.index_timing.rsi_lookback             # fit and nominate on train/validation only
python3 -m experiments.index_timing.rsi_lookback --holdout   # reveal the locked holdout; same training and validation
python3 -m experiments.index_timing.rsi_lookback --soxx
python3 -m experiments.index_timing.rsi_lookback --soxx --holdout
```

The full holdout results are in [results.json](../../pages/research/rsi-lookback/results.json) and [results-soxx.json](../../pages/research/rsi-lookback/results-soxx.json). On first run the commands download the full daily histories from Yahoo's chart endpoint and cache them under `data/index-timing/`.

To detect vendor revisions, compare the `coverage` SHA-256 prefixes for the cutoff run: SPX `87a9aacb73da`, NDX `9efc71e5d3df`, SOX `63980b5ace24`, VIX `82e1a1c03e08`, VXN `e7e42adb4793`. The final-window SOXX coverage hash starts with `459830656eb6`; the script prints `selected: 2` only once the final-window scores are present.

The JSON includes normalized date/close hashes for detecting vendor revisions, full factor statistics and the timing strata for each tested lookback. For an offline replay or a source comparison, add `--data <dir>` using `_GSPC.csv`, `_NDX.csv`, `_SOX.csv`, `_VIX.csv` and `_VXN.csv`, with `date` (ISO) and `close` columns, ascending by date (other columns ignored), and `SOXX.csv` instead of `_SOX.csv` for `--soxx`. Do not truncate the warmup. For the secondary check, [FRED's CSV endpoint](https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQ100&cosd=1994-01-01&coed=2026-11-20) takes the series IDs in the table; discard missing observations. The [Nasdaq SOX historical endpoint](https://api.nasdaq.com/api/quote/SOX/historical?assetclass=index&fromdate=1994-05-04&todate=2026-11-20&limit=8500) yields `data.tradesTable.rows` with `date` (MM/DD/YYYY) and `close` (strip commas). Join by ISO date, with no filling from other dates. Raw vendor data is not redistributed.

## Coverage and limits

- **No execution or costs.** Returns are close-to-close price changes; there is no execution, cost, dividend or profitability test. The lookbacks are alternatives to one indicator, not trading strategies.
- **Overlapping data.** Sessions overlap, so intervals come from 2,000 paired circular block resamples within each index and window at 21 and 63 sessions. Intervals are individual, not multiple-test-adjusted, and the three indices move together.
- **Same-history selection.** The validation and final windows overlap the historical studies that shipped RSI(2); the final window is a holdout for these lookback comparisons, not prospective evidence for the original rule. SPX and NDX in the SOXX comparison overlap the original study.
- **Source sensitivity.** Early vendor history differs: the second-feed substitution flips the validation order of 7 vs 5 and leaves all paired intervals crossing zero. Earlier SOXX training prices could not be cross-checked against Nasdaq's history.
- **Scope.** The study covers five Wilder lookbacks on three indices and the SOXX comparison; it does not extend to individual tickers.

## Sources

- Yahoo Finance daily closes for `^GSPC`, `^NDX`, `^SOX`, `SOXX`, `^VIX` and `^VXN`
- [FRED](https://fred.stlouisfed.org/) series SP500, NASDAQ100, VIXCLS and VXNCLS; [Nasdaq SOX history](https://indexes.nasdaq.com/Index/History/SOX)
- [iShares Semiconductor ETF (SOXX)](https://www.ishares.com/us/products/239705/ishares-semiconductor-etf)

This study is published for information only; it is not financial or investment advice.
