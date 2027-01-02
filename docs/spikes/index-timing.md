# Which indicators mark a good time to buy or to sell?

**None of the readings tested reliably timed the market.** Overbought readings, low implied volatility, strong breadth, new all-time highs, an inverted yield curve since 2005 and "sell in May" were followed by positive average returns, not lower ones, and going to cash on each cost return. A close more than 1% below the 200-day average marked larger swings, not lower returns: on the S&P 500 since 1929 the next month was 1.5 times as volatile, and 27% of such sessions were followed by a further 10% fall within three months against 9% above the average. Acting on it cut the deepest drawdown from −55.3% to −20.2% and the return from 11.1% to 9.5% a year. A few stress readings were followed by above-average returns when averaged over every session they held, but counted once per episode from its first session, most of that advantage disappears: the gains came from sessions deep inside long selloffs. Waiting in cash for such a reading lost to investing at once from about two start dates in three.

## How the test worked

- Yahoo daily closes through 2026-11-20: `^GSPC` from 1927-12-30, `^NDX` from 1985, `^SOX` from 1994, `^SP500TR` from 1988, `^VIX` from 1990, `^VXN` from 2001, `^VIX3M` from 2006, `^TNX` and `^IRX` from 1970, HYG and IEF from 2007, and today's S&P 500, Nasdaq-100 and SOX members from 2000 for breadth. Index levels exclude dividends.
- A reading at the close of session *t* uses data through *t*. Outcomes cover closes *t*+1 to *t*+*h* measured from close *t*, for *h* of 5, 21, 63, 126 and 252 sessions, and a session counts only when all *h* later closes exist.
- Three questions are kept apart: higher returns after a reading (buy), lower returns after it (sell), and larger swings after it (risk: forward volatility, and the share of sessions followed by a close at least 10% lower within 63 sessions).
- Sessions in a state overlap and cluster, so each result is given three ways where it matters: every session in the state, episodes (runs of the state, bridged over gaps of up to 5 sessions), and independent entries (the first session of each episode, kept only when at least *h* sessions after the previous one). Intervals are 95% circular block bootstraps of the difference in mean log return, in points.
- The thresholds came from a 2005–2026 scan, so earlier history is out of sample for them. Price-only rules were run on the S&P 500 by subperiod: 1928–1949, 1950–1969, 1970–1989, 1990–2004, 2005–2015 and 2016–2026.
- The port of the twelve rules matched all 204 cells of the documented 2005–2026 table and the published calculations on every session. The timing-read tables and the 200-day, trend-exit, drawdown, VIX, RSI, term-structure, yield-curve, waiting, variance-risk-premium, first-pullback, weekly TD, breadth and 10-year-yield figures were then recomputed from the raw files by separate code that shared nothing with the first run; none differed beyond rounding. The credit, realized-volatility, volatility-targeting, calendar and new-high figures, and the cash tests other than the VIX's, come from the first run only.

## Sell side

No bearish reading passed on the S&P 500 or the Nasdaq-100 at any horizon.

| Reading | What followed | Acting on it |
| --- | --- | --- |
| Below the 200-day average | S&P 500 1929–2026: +0.32% over 21 sessions against +0.79% above it; difference −0.64 [−1.38, +0.12]; reversed in 2016–2026 (+2.18% against +0.94%) | See Cutting risk |
| VIX at 15 or lower | 1990–2026: next 252 sessions +11.1%, higher 88% of the time, against +9.8% and 78% | Cash while it held: 8.7% a year against 10.6%, same −55% drawdown |
| RSI (2-day) at 90 or higher | Since 1990: +0.05% over 5 sessions against +0.22%, +0.72% over 21 against +0.82%. Before 1990 it was followed by higher returns | 9.8% a year against 11.1% |
| VIX/VIX3M at 0.85 or lower | 2006–2026: +1.44% over 63 sessions against +2.89%; lower, still positive | 9.3% a year against 10.9% |
| Yield curve at 0 or below | 63 sessions: −5.24 [−8.7, −2.1] in 1970–2004, +3.01 [+0.9, +5.2] in 2005–2026; seven inversions in all | 10.2% a year against 11.1% |
| TD Sequential sell 9, daily and weekly | The same or higher returns | 10.1% a year against 11.1% (daily) |
| Breadth strong (880 or above) | 2000–2026: +0.61% over 21 sessions against +0.65%; +2.51% over 63 against +1.81% | Cash while 80% or more were above their 20-day average: 7.5% a year against 8.6% |
| New all-time high | +1.49% over 63 sessions against +1.96%, calmer month after | – |
| May to October | Going to bills from May to October cut the S&P 500 total return from 11.1% a year to 8.6% (1988–2026) | – |

September is the one calendar effect that held in every subperiod (−1.97 points against other months [−3.22, −0.74], 99 Septembers), with 55% of Septembers since 2005 still rising.

Not tested here, and with published evidence of lower returns after high readings: aggregate short interest (Rapach, Ringgenberg and Zhou 2016), the excess bond premium (Gilchrist and Zakrajšek 2012) and aligned investor sentiment (Huang, Jiang, Tu and Zhou 2015). The sell-side conclusion covers the readings in this table only.

## Cutting risk

| Reading | Next-21-session volatility | Further 10% fall within 63 sessions | Return |
| --- | --- | --- | --- |
| Below the 200-day average, S&P 500 1929–2026 | 20% against 13% (1.54×), every subperiod | 27% against 9% (gap 18 points [11, 25]) | No reliable difference |
| 10% or more below the 52-week high, S&P 500 1929–2026, 103 episodes | 23% against 13% | 31% against 9% | +0.43% over 21 sessions against +0.72%; +8.2% over 252 against +7.9%; sign changes by subperiod |
| HYG/IEF 0.5% below its 50-day average, 2007–2026 | 22% against 15% | 26% against 12% | +2.0% over 63 sessions against +2.7% |
| VIX/VIX3M at 1.00 or higher, 2006–2026 | 2.2× | – | 63 sessions: −1.50 in 2006–2015, +5.23 in 2016–2026 |
| Variance risk premium at 0 or below | 1.4× | – | No reliable difference |
| 20-day volatility 1.25× its 1-year level | 1.4× to 1.5× | – | Higher returns after it in 1929–2004, lower from 2005 |

**Acting on the 200-day reading** (in the market while the regime is normal, cash at the 3-month bill yield, traded at the next close, no costs). The regime turns higher-risk 1% below the average and back to normal 1% above it.

| Series | Rule | Held |
| --- | --- | --- |
| S&P 500 total return, 1988–2026: return a year | 9.5% (9.2% with 10 bp a switch) | 11.1% |
| Volatility | 11.6% | 17.8% |
| Deepest drawdown | −20.2% | −55.3% |
| Exits; bought back at a higher price | 54; 48 | – |
| S&P 500 price index, 1929–2026, cash at 0%: deepest drawdown | −55.0% | −86.2% |

From 2005 the rule trailed holding by 2.0 to 3.5 points a year on the S&P 500, Nasdaq-100 and SOX. In October 1987 it sold after the crash. Its gains over the long sample came from three bear markets (1930–32, 2007–09, 1937–38). Volatility targeting (exposure of 15% over 20-day realized volatility, capped at 1) did the same job at a smaller cost: volatility 13.1% against 17.8% and deepest drawdown −43.7% against −55.3% for 0.8 points of return a year.

## Buying

Differences are state against all other sessions.

| Reading | Every session in the state | From the first session | Notes |
| --- | --- | --- | --- |
| Variance risk premium at 200 or more, S&P 500 1990–2026, 184 episodes | 63 sessions: +4.09% against +1.84%; +2.15 [+0.95, +3.39]; positive in 1990–2004, 2005–2015 and 2016–2026 | +2.65% against +2.43% for all sessions (86 entries) | Nothing at 252 sessions. Nasdaq-100: +0.95 [−1.93, +3.37] |
| VIX at 30 or higher, 54 episodes | 63 sessions: +6.80% against +2.05%; +4.23 [−0.06, +8.06]. 252 sessions: +11.22 [+3.79, +17.48] | 252 sessions: +7.7% against +10.2% (15 entries) | 25% of sessions followed by a further 10% fall. VXN at 33 or higher fails on 2001–2026 |
| RSI (2-day) at 10 or lower, S&P 500 since 1990, 403 episodes | 5 sessions: +0.66% against +0.14%; +0.51 [+0.33, +0.70] | Excess +0.34% over 5 sessions | Nothing in 1928–1989 (658 episodes). A one-week effect |
| First 5% pullback from a 52-week high, S&P 500 since 1929 | – | 63 sessions from the touch: +4.42% against +1.92%, higher 76% of the time against 64%; +2.51 [+1.01, +3.89]; 120 touches | Positive in all six subperiods, flat in 1970–1989. Gone by 252 sessions. Deeper first touches (10% to 40%) show nothing |
| Weekly TD Sequential buy 9 | Nasdaq-100, 21 sessions: +3.87 [+1.68, +6.72]. S&P 500: +1.42 [−0.15, +3.16] | – | 23 and 54 episodes |
| Breadth at 220 or below, 2000–2026, 87 episodes | 21 sessions: +2.56% against +0.49%; +1.93 [+0.64, +3.17]. 63 sessions: +5.01% against +1.65% | 63 sessions: +1.88 [+0.39, +3.35] | Rebuilt from today's members, so survivorship-biased |
| 10-year yield down 50 bp or more over 63 sessions, since 1970, 110 episodes | 63 sessions: +4.71% against +1.85%; +2.73 [+1.00, +4.38] | – | Absent in 2005–2015. One of about fifty rate and credit tests |

No return edge after: 12-month momentum, the 52-week drawdown state, calm realized volatility, VIX backwardation, credit, the yield curve and the daily TD buy 9 (its 2005–2026 result reverses in 1928–2004).

**Waiting for a dip.** On the S&P 500 total return with cash at the bill yield, from every month start since 1988: waiting for a close 10% below the 52-week high was ahead of investing at once from 32% of starts after one year, level from 20% and behind from 49% (mean −3.6%), and ahead from 29% after five years (mean −9.2%). Waiting for a 20% drawdown or for VIX 30 did worse.

## The timing read

The timing read shows two readings and what followed their combinations.

- **Risk regime**, with memory: higher-risk from a close 1% or more below the 200-day average until a close 1% or more above it.
- **Stress conditions**: variance risk premium at 200 or more; implied volatility at its fear level (VIX 30, VXN 33); RSI (2-day) at 10 or lower; weekly TD buy 9; and the first pullback from a 52-week high (5% for the S&P 500, 10% for the Nasdaq-100) within its first 21 sessions.

Next 63 sessions, S&P 500, 1990-01-02 to 2026-11-20 (median change; share of sessions or entries that were higher):

| Regime · conditions met | Sessions | Episodes | Every session | Once per episode | 1 entry in 10 lost more than | Further 10% fall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal · none | 4,566 | 118 | +2.7%, 70% | +4.2%, 82% (66 entries) | −5.0% | 8% |
| Normal · one | 1,843 | 264 | +4.0%, 78% | +3.5%, 74% (93) | −4.8% | 7% |
| Normal · two or more | 539 | 160 | +5.6%, 81% | +4.4%, 76% (71) | −5.9% | 13% |
| Higher-risk · none | 881 | 65 | +1.3%, 55% | +1.6%, 70% (33) | −11.4% | 35% |
| Higher-risk · one | 811 | 103 | +2.7%, 61% | +3.6%, 62% (45) | −8.4% | 30% |
| Higher-risk · two or more | 630 | 101 | +6.9%, 75% | +4.5%, 70% (47) | −7.4% | 26% |
| All sessions | 9,270 | – | +3.2%, 70% | – | – | 14% |

- **Averaged over sessions, more conditions meant higher returns.** Mean next-63-session change with none, one, two, and three or more met: +1.5%, +2.8%, +5.3% and +7.9%. The order held under 13 variations of the thresholds and in each of 1990–2004, 2005–2015 and 2016–2026.
- **From independent entries it mostly does not.** The same means are +2.8%, +2.1%, +3.2% and +4.8% (74, 112, 97 and 51 entries). Five episodes hold 32% of the sessions of the higher-risk regime with two or more met (1990, 2001, 2002, 2003 and 2009).
- **No combination was followed by losses from entry**, and the regime separates risk: a further 10% fall followed 26% to 35% of higher-risk sessions against 7% to 13% of normal ones.
- **The higher-risk regime with no condition met** had the lowest average over sessions (−0.9% mean) in 1990–2004 and 2005–2015, not in 2016–2026.
- **Nasdaq-100, 2001–2026:** the count has no such record. In 2001–2002 the VXN stayed above 33 while the index fell, so two or more conditions in the higher-risk regime were followed by −2.5% on average in 2001–2004 and by a further 10% fall 52% of the time over the whole span. From 2005 the pattern matches the S&P 500.
- **Limits.** The five conditions and the Nasdaq-100 pullback size were chosen on this same history, so the table describes the past and is not an out-of-sample test. SOX and single tickers were not tested: they show their regime and conditions without an outcome table.

The [RSI lookback follow-up](rsi-lookback.md) holds the other conditions fixed and measures which cells move if the RSI flag changes. It supports keeping the 2-day rule and does not replace these tables.

On 2026-11-20 both indices were in the higher-risk regime with four conditions met (variance risk premium, fear level, oversold, first pullback).

## Reproduce

From the repository root:

```sh
python3 -m experiments.index_timing.evidence --through 2026-11-20
```

The full result is in [evidence.json](../../pages/research/index-timing/evidence.json). On first run the command downloads the full daily histories from Yahoo's chart endpoint and caches them under `data/index-timing/`. Add `--data <dir>` to read `_GSPC.csv`, `_NDX.csv`, `_VIX.csv` and `_VXN.csv` from local files instead, with `date` and `close` columns ascending by date (other columns ignored). The script rebuilds the S&P 500 and Nasdaq-100 tables from the same per-session function as the published readings; the `exit` block is a separate static study, carried through unchanged. The other tables in this article came from one-off scripts over the same files and are not in the repository.

## Coverage and limits

- **Single stocks:** the stock-panel run did not finish. The panel holds today's members only, which inflates every long-side figure, so nothing from it is published.
- **Series not tested:** sentiment surveys, put/call ratios, valuation and credit spreads from FRED were not tested: the series could not be fetched for this run.
- **Open candidates:** the 10-year-yield reading and the first-pullback event are candidates for their own rows, after a check on data the selection did not see.
- **Selection:** the five timing conditions and the Nasdaq-100 pullback size were chosen on the same history shown here. The tables describe the past and are not an out-of-sample test. SOX and single tickers were not tested.
- **Overlapping windows:** neighbouring sessions' outcomes overlap, so every table reports independent entries alongside the session averages; episodes bridge gaps of up to 5 sessions.

## Sources

- **Variance risk premium.** Higher returns over one to three months: Bollerslev, Tauchen and Zhou 2009 ([working paper](https://repec.econ.au.dk/repec/creates/rp/08/rp08_48.pdf)), quarterly R² 6.8% on 1990–2007; Bekaert and Hoerova 2014 ([ECB WP 1675](https://www.ecb.europa.eu/pub/pdf/scpwps/ecbwp1675.pdf)) find a smaller effect with better variance models and none from the squared VIX alone.
- **VIX level.** Giot ([working paper of the 2005 article](https://research.dial.uclouvain.be/bitstreams/995d05e0-4d85-40d7-8ea7-3391a0e4365e/download)) finds higher and more dispersed 20-day returns above the VIX's 90th percentile and poor results for the VXN in 1995–2000.
- **Oversold readings since about 1990.** S&P 500 daily autocorrelation turned from +0.10 before March 1999 to −0.08 after, linked to index products: Baltussen, van Bekkum and Da 2019 ([paper](https://www3.nd.edu/~zda/Indexing.pdf)).
- **Buying dips and waiting.** Of 196 buy-the-dip rules on the S&P 500, 1965–2025, more than 60% trailed holding and none passed a multiple-test bar: Cao, Chong and Villalon 2025 ([AQR](https://www.aqr.com/-/media/AQR/Documents/Alternative-Thinking/AQR-Alternative-Thinking---Hold-the-Dip.pdf?sc_lang=en)). A lump sum beat a three-month schedule in 68% of one-year windows: Finlay and Zorn 2023 ([Vanguard](https://corporate.vanguard.com/content/dam/corp/research/pdf/cost_averaging_invest_now_or_temporarily_hold_your_cash.pdf)).
- **Trend exits as risk control.** Marginal and statistically indistinguishable from holding once look-ahead is removed: Zakamulin 2016 ([paper](https://c.mql5.com/forextsd/forum/205/Revisiting%20the%20Profitability%20of%20Market%20Timing%20with%20Moving%20Averages__1.pdf)). Gains from risk reduction, and stop-losses add nothing on the S&P 500: Clare, Seaton, Smith and Thomas 2013 ([paper](https://openaccess.city.ac.uk/17842/8/BLACKBOX%20%20%20SSRN-id2126476.pdf)). Trend may fail in fast crashes such as 1987: Hurst, Ooi and Pedersen 2017 ([paper](https://fairmodel.econ.yale.edu/ec439/hurst.pdf)).
- **Volatility targeting.** Lower drawdowns and tails on US equities 1927–2017: Harvey et al. 2018 ([paper](https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf)); Moreira and Muir 2017 ([NBER w22208](https://www.nber.org/system/files/working_papers/w22208/w22208.pdf)); disputed out of sample by Cederburg, O'Doherty, Wang and Yan 2020 ([paper](https://www.lehigh.edu/~xuy219/research/COWY.pdf)).
- **Yield curve.** A recession signal about four quarters ahead: Estrella and Mishkin 1996 ([New York Fed](https://www.newyorkfed.org/medialibrary/media/research/current_issues/ci2-7.pdf)).
- **Valuation.** Shiller earnings yield explains 24% of ten-year returns and none of one-month returns: Asness, Ilmanen and Maloney 2017 ([AQR](https://www.aqr.com/-/media/AQR/Documents/Insights/White-Papers/Market-Timing-Sin-a-Little.pdf)); Goyal and Welch 2008 ([paper](https://www.johnhcochrane.com/s/Goyal_Welch.pdf)).
- **Calendar.** Jacobsen and Zhang ([paper](https://www.tias.edu/docs/default-source/Kennisartikelen/ssrn-id2154873.pdf)) find "sell in May" persisted out of sample to 2011; the 2016–2026 reversal above is this record's own result.
- **Lower returns after high readings, not tested here.** Aggregate short interest: Rapach, Ringgenberg and Zhou 2016 ([paper](https://down.aefweb.net/WorkingPapers/w716.pdf)).
- **Searching many rules.** The best of 7,846 technical rules fails out of sample: Sullivan, Timmermann and White 1999 ([paper](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf)); Bajgrowicz and Scaillet 2012 ([paper](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Bajgrowicz_Scaillet.pdf)). Published predictors return 58% less after publication: McLean and Pontiff 2016.
- **Combining.** Averages of weak forecasts beat single predictors out of sample, mainly around recessions: Rapach, Strauss and Zhou 2010; Neely, Rapach, Tu and Zhou 2014 ([working paper](https://files.stlouisfed.org/files/htdocs/wp/2010/2010-008.pdf)). No published test of a stress-condition count or of breadth washouts was found.

Data: Yahoo Finance daily closes for the indices and market series above.

This study is published for information only; it is not financial or investment advice.
