# Which TradingAgents model picks stocks best?

**Claude's frontier models ran the best book, but no lab's book is statistically distinguishable from luck.** Each AI lab was treated as one forecaster that always uses its newest model. It traded every rating that model published on [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/), long for Overweight and short for Underweight, with at most 5% of equity in one stock, and was measured against the equal-weight average of the covered stocks. From July 2 to December 4, 2026, when all three current families were publishing, Claude's book gained 15.7% on that benchmark, Gemini's 5.0% and GPT's 1.9%. Their information ratios were similar (1.3 to 1.7), every 95% interval for them includes zero, and after allowing for the 16 books tested, the probability that any family's true information ratio is positive is under 10%. Call by call, the ratings did carry information: for each of the three, the average 21-day alpha per call was positive with an interval above zero, but on the 522 calls Claude and GPT both made, neither was better. Every book here was replayed independently with shares and cash and matched to within 10⁻⁹ a day. The test covers 2,797 ratings by 22 models on 80 tickers from March 1 to December 3, 2026, and was not registered in advance.

![Cumulative active return of each family's capped book against the equal-weight universe.](../../pages/research/altair-tradingagents/families.svg)

## How the strategy trades

Every book follows the same rules, written so that it could be run by hand from the published reports.

| Step | Rule |
|---|---|
| Signal | A report's rating: Overweight or Buy means long, Underweight or Sell means short, Hold means no position. Each report carries an analysis date, which can fall on a weekend; the report can be published after that day's close. |
| Entry | Market-on-open on the first trading day after the analysis date and after the report's run started, the first price at which the rating could have been traded. Reports written more than three days after their analysis date are left out. |
| Sizing | At every open, each position is traded to 1/N of equity, where N is the number of positions or 20, whichever is larger. No position starts a day above 5%; with fewer than 20 positions the rest stays in cash. Longs and shorts are sized alike. |
| Holding | Between opens a position keeps its shares, so its weight drifts with its price and with the book's equity until the next open. |
| Renewal | A new rating for a ticker takes effect at the next open. The same direction keeps the position and restarts its clock; the other direction reverses it at that open; Hold closes it at that open. |
| Time exit | A position 21 trading sessions after the rating that opened or last renewed it is sold or covered market-on-close on that 21st session, even if a new rating arrives the next morning. |
| Prices | Yahoo Finance daily opens and closes, adjusted for splits and dividends. Fills are exactly at the open or close: no spread, slippage or market impact. |
| Shorts | Always borrowable, with no borrow fee; short proceeds and idle cash earn nothing. |
| Costs | None in the main figures; the trading table also shows the book after 10 basis points per side on every traded dollar. |
| Benchmark | The active return subtracts, session by session, the equal-weight basket of the 79 covered stocks other than SPY times the book's net exposure: overnight (close to open) and intraday (open to close). That leaves the stock-picking part of the return. "Unhedged" is the long/short book alone. |
| Calendar | A book's statistics run from its first to its last day with a position; days in between with nothing held count as flat days. |

For example, a book holding 12 positions puts 5% in each at the open and keeps 40% in cash; with 30 positions each gets 3.3%. When a rating flips from Overweight to Underweight, the long earns the overnight move into the next open, is sold there and replaced by a short at the same price.

The per-call test is separate: it scores every directional call on its own, entered at the same open and held exactly 10 or 21 trading days, whether or not a later rating replaced it.

## Results by model family

Each family is one forecaster: its book trades the newest rating any of its models published for a ticker, and when two of its models rated one ticker on the same date, the higher version's call counts (45 calls were replaced this way). "Since Jul 2" covers the days all three current families were publishing. [Download every family metric (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Book days | Active return | Information ratio | Since Jul 2 | Equal weight | Per-call 21d alpha | Trades | Biggest trade's share |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `claude` | Jun 1 – Dec 4 | 13.0% | 1.7 | 15.7% | 14.9% | 3.43% | 248 | 13% |
| `glm` | Jun 23 – Oct 8 | 5.3% | 2.3 | – | 11.2% | 3.60% | 46 | 30% |
| `gemini` | Jul 2 – Dec 4 | 5.0% | 1.3 | 5.0% | 19.3% | 1.97% | 153 | 21% |
| `gpt` | Jun 2 – Dec 4 | 4.7% | 1.3 | 1.9% | 43.1% | 2.47% | 164 | 34% |

- **Claude's lead comes from two models.** Of its book's gain, `claude-opus-5-5` added 10.9 points and `claude-opus-4-8` 3.9, while `claude-opus-4-7` (one date in May) lost 1.3 and `claude-opus-5` lost 1.2.
- **Equal weighting rewards luck.** Splitting the whole book across however few positions are open put 62% of GPT's book in one long CRDO position in June and all of Gemini's in one short NVDA position in the last week. Those single trades made 24.6 of GPT's 38.4 points and 10.1 of Gemini's 18.5, which is why their equal-weight returns (43.1% and 19.3%) dwarf their capped ones.
- **GLM stopped publishing in October** and has no "since Jul 2" figure.

### Active return

The capped book's return against the universe, with its statistical weight. [Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Days | Active return | Annualized | Tracking error | Information ratio | 95% interval | t-stat | P(IR > 0) | Deflated P(IR > 0) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 131 | 13.0% | 26% | 14.3% | 1.7 | −0.7 to 4.0 | 1.2 | 89% | 1.3% |
| `glm` | 76 | 5.3% | 19% | 7.5% | 2.3 | −0.2 to 5.1 | 1.3 | 90% | 8.9% |
| `gemini` | 109 | 5.0% | 12% | 9.1% | 1.3 | −1.5 to 4.1 | 0.8 | 80% | 1.1% |
| `gpt` | 130 | 4.7% | 9% | 7.0% | 1.3 | −1.1 to 3.6 | 0.9 | 83% | 0.6% |

- **No family's book is significant.** Every 95% interval for the information ratio includes zero, and t-statistics run from 0.8 to 1.3, short of the 2 usually asked for.
- **Deflating for the search makes that clearer.** Sixteen books were tested here, so the best of them would look good by chance; after that adjustment, the probability that a family's true information ratio is above zero is 1.3% for Claude, 0.6% for GPT, 1.1% for Gemini and 9% for GLM.

### Risk

[Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Max drawdown | Longest drawdown (days) | Calmar | Sortino | Daily VaR 95% | Daily CVaR 95% | Skew | Excess kurtosis | Up days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 5.1% | 48 | 5.2 | 2.8 | 1.52% | 1.85% | 0.38 | 1.58 | 52% |
| `glm` | 1.3% | 28 | 14.4 | 3.9 | 0.85% | 1.07% | 0.28 | 1.39 | 50% |
| `gemini` | 3.5% | 50 | 3.4 | 2.0 | 0.95% | 1.27% | 0.25 | 1.42 | 50% |
| `gpt` | 4.7% | 69 | 2.0 | 2.1 | 0.64% | 0.85% | 0.34 | 0.49 | 55% |

- **Claude took the most risk for its return:** a 5.1% maximum drawdown, a longest losing spell of 48 trading days, and a 1-in-20 daily loss of 1.5% against the universe.
- **Returns were skewed to the upside.** Every family has positive skew, and fat tails (excess kurtosis of 0.5 to 1.6), so a few large days carry the results.

### Market exposure

[Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Unhedged return | Beta to SPY | Alpha vs SPY a year | Alpha t-stat | Correlation to SPY | Gross exposure | Net exposure |
|---|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 27.9% | −1.39 | 45% | 1.5 | −0.74 | 70% | −25% |
| `glm` | 4.4% | −0.19 | 17% | 1.2 | −0.25 | 38% | −2% |
| `gemini` | 3.7% | −0.01 | 9% | 0.7 | −0.03 | 58% | 17% |
| `gpt` | 12.9% | −1.13 | 21% | 0.8 | −0.71 | 62% | −41% |

- **Claude's and GPT's money came partly from being short a falling group.** Unhedged, their books made 27.9% and 12.9%, with betas to SPY of about −1.4 and −1.1: on average they were 25% and 41% net short. Gemini was 17% net long, with a beta near zero.
- **Alpha against SPY is not significant either.** Claude's 45% a year has a t-statistic of 1.5; GPT's and Gemini's are under 1.

### Trading

[Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Trades | Hit rate | Payoff ratio | Expectancy per trade | Profit factor | Long points | Short points | Median hold (days) | Turnover / year | After 10 bp a side | Break-even cost | A day late |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 248 | 48% | 1.57 | 1.17% | 1.55 | 2.0 | 10.7 | 5 | 42× | 10.6% | 59 bp | 12.0% |
| `glm` | 46 | 57% | 1.55 | 2.19% | 2.11 | 1.0 | 4.3 | 6 | 17× | 4.8% | 101 bp | 6.4% |
| `gemini` | 153 | 47% | 1.47 | 1.42% | 1.34 | 2.4 | 2.6 | 13 | 25× | 3.9% | 47 bp | 5.4% |
| `gpt` | 164 | 51% | 1.16 | 0.96% | 1.25 | 2.0 | 2.7 | 11 | 26× | 3.2% | 34 bp | 4.1% |

- **Fewer than half of Claude's trades beat the universe (48%).** Its winners were 1.6 times the size of its losers, so each trade added 1.2% on average.
- **Costs would not erase the edge.** At 10 basis points a side every family keeps most of its return (Claude 10.6% of 13.0%), and each break-even cost, 34 to 101 basis points a side, is above what liquid US stocks cost to trade. Borrow fees, not modeled, would cut most from the net-short Claude and GPT books.
- **The edge is not in the first session.** Entering every rating a day later moves each family's result by about a point or less (Claude 12.0% against 13.0%).
- **Claude's gains came from its shorts:** 10.7 points against 2.0 from its longs.

### Signal quality

How well each family's individual calls ranked and predicted stocks, independent of sizing. [Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Calls | Dates | Per-call 21d alpha | 95% interval | Hit rate | Mean IC | IC IR | IC t-stat | Dates with IC > 0 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 424 | 33 | 3.43% | 1.73% to 5.21% | 55% | 0.16 | 0.64 | 3.3 | 70% |
| `glm` | 71 | 9 | 3.60% | −0.47% to 7.70% | 61% | 0.19 | 0.57 | 1.6 | 62% |
| `gemini` | 386 | 22 | 1.97% | 0.57% to 3.73% | 52% | 0.17 | 0.68 | 3.1 | 81% |
| `gpt` | 610 | 38 | 2.47% | 1.44% to 3.54% | 53% | 0.14 | 0.50 | 2.8 | 68% |

The calls carry more evidence than the books. For Claude, GPT and Gemini, the average 21-day alpha per call has a 95% interval above zero, the ratings' rank correlation with later returns averaged 0.14 to 0.17 with t-statistics near 3, and it was positive on 68% to 81% of dates. GLM's nine dates are too few to tell. A book spends long stretches in a few positions or flat, which is why its statistics are weaker than the calls behind it.

### Monthly active return

The capped book's active return by calendar month. [Download (CSV)](../../pages/research/altair-tradingagents/family_monthly.csv)

| Family | Jun 2026 | Jul 2026 | Aug 2026 | Sep 2026 | Oct 2026 | Nov 2026 | Dec 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `claude` | −4.9% | 8.2% | −1.0% | −0.5% | 7.6% | 4.2% | −0.6% |
| `glm` | −0.9% | 4.9% | 0.6% | 0.7% | 0.0% | – | – |
| `gemini` | – | 3.9% | −2.1% | 0.4% | 1.4% | 1.0% | 0.4% |
| `gpt` | 2.5% | 2.2% | 0.4% | −3.5% | 1.6% | 1.7% | −0.1% |

The models behind each family, with the dates their calls were used: [download (CSV)](../../pages/research/altair-tradingagents/family_models.csv)

| Family | Model | Calls used | Calls |
|---|---|---|---:|
| `claude` | `claude-opus-4-7` | May 31 – May 31 | 26 |
| `claude` | `claude-opus-4-8` | Jun 1 – Jun 28 | 195 |
| `claude` | `claude-fable-5` | Jul 7 – Aug 1 | 41 |
| `claude` | `claude-opus-5` | Aug 7 – Sep 4 | 74 |
| `claude` | `claude-opus-5-5` | Sep 23 – Dec 3 | 702 |
| `claude` | `claude-fable-5-1` | Oct 24 – Nov 9 | 16 |
| `claude` | `claude-fable-5-2` | Nov 11 – Nov 28 | 8 |
| `gemini` | `gemini-3-5-flash` | Jul 1 – Jul 25 | 96 |
| `gemini` | `gemini-3-6-flash` | Aug 1 – Aug 22 | 56 |
| `gemini` | `gemini-3-7-flash` | Aug 27 – Sep 3 | 28 |
| `gemini` | `gemini-3-8-flash` | Sep 9 – Sep 28 | 76 |
| `gemini` | `gemini-3-8-flash-high` | Oct 3 – Oct 8 | 113 |
| `gemini` | `gemini-4-argon` | Oct 14 – Oct 21 | 100 |
| `gemini` | `gemini-4-hydrogen-xhigh` | Nov 26 – Nov 26 | 2 |
| `glm` | `glm-5-2` | Jun 22 – Aug 27 | 107 |
| `glm` | `glm-5-3` | Sep 9 – Sep 9 | 2 |
| `gpt` | `gpt-5-5` | Jun 1 – Jul 21 | 248 |
| `gpt` | `gpt-5-6-sol` | Aug 1 – Sep 3 | 85 |
| `gpt` | `gpt-6-astra` | Sep 9 – Nov 17 | 471 |
| `gpt` | `gpt-6-sol` | Oct 3 – Oct 3 | 58 |
| `gpt` | `gpt-6-1-sol` | Oct 3 – Oct 3 | 5 |
| `gpt` | `gpt-6-2-astra` | Nov 21 – Dec 3 | 210 |

## Family head-to-head on the same calls

Pairs of families that rated the same ticker on the same date, scored by 21-day alpha against the universe (Hold counts as zero). The interval is for the difference and resamples analysis dates. [Download (CSV)](../../pages/research/altair-tradingagents/family_head_to_head.csv)

| Family A | Family B | Shared calls | Dates | A alpha | B alpha | A right when they disagreed | 95% interval of A − B |
|---|---|---:|---:|---:|---:|---:|---:|
| `claude` | `gpt` | 522 | 22 | 2.44% | 2.41% | 124 of 230 | −1.45% to 1.14% |
| `gemini` | `gpt` | 441 | 20 | 1.77% | 2.04% | 122 of 238 | −1.86% to 1.56% |
| `claude` | `gemini` | 332 | 14 | 2.14% | 1.40% | 93 of 194 | −1.13% to 2.76% |
| `glm` | `gpt` | 109 | 9 | 2.34% | −0.03% | 35 of 57 | 0.01% to 4.60% |
| `claude` | `glm` | 81 | 6 | 0.33% | 0.61% | 22 of 43 | −1.60% to 1.08% |
| `gemini` | `glm` | 71 | 7 | 1.60% | 0.12% | 19 of 34 | −0.98% to 3.58% |

Claude, GPT and Gemini each won about half of their disagreements, and every interval among them includes zero. GLM beat GPT on 109 shared calls over nine dates, with an interval that barely excludes zero.

## Results by model

The same tests on each model alone, for models with at least 40 directional calls. Rows compare different months, so most of the spread between them is the market of those months. The [full report](../../pages/research/altair-tradingagents/report.html) has the risk, exposure, trading and signal tables for every model. [Download every model metric (CSV)](../../pages/research/altair-tradingagents/models.csv)

| Model | Book days | Active return | Information ratio | Equal weight | Per-call 21d alpha | Trades | Biggest trade's share |
|---|---|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | Sep 24 – Dec 4 | 12.3% | 3.6 | 13.3% | 3.88% | 161 | 14% |
| `glm-5-2` | Jun 23 – Sep 28 | 5.3% | 2.4 | 11.3% | 3.58% | 45 | 30% |
| `gemini-3-8-flash-high` | Oct 5 – Nov 6 | 5.2% | 3.3 | 5.2% | 2.60% | 75 | 17% |
| `gpt-6-sol` | Oct 5 – Nov 2 | 3.7% | 10.3 | 3.7% | 3.36% | 57 | 23% |
| `gpt-6-astra` | Sep 10 – Dec 4 | 3.5% | 1.8 | 2.4% | 2.45% | 72 | 35% |
| `gemini-3-5-flash` | Jul 2 – Aug 24 | 3.4% | 3.2 | 8.8% | 3.21% | 23 | 31% |
| `claude-opus-4-8` | Jun 2 – Jul 28 | 3.1% | 1.4 | 9.3% | 5.12% | 37 | 40% |
| `gemini-3-8-flash` | Sep 10 – Nov 2 | 2.7% | 2.3 | 2.0% | 0.61% | 48 | 44% |
| `gemini-4-argon` | Oct 15 – Nov 19 | 0.8% | 0.6 | 0.8% | 1.47% | 65 | 91% |
| `gpt-5-5` | Jun 2 – Aug 19 | 0.6% | 0.4 | 33.6% | 4.00% | 51 | over 100% |
| `claude-opus-5` | Aug 10 – Oct 6 | −1.5% | −2.0 | −3.3% | −0.01% | 29 | — |
| `gpt-5-6-sol` | Aug 3 – Oct 5 | −2.0% | −2.0 | −4.4% | −2.57% | 19 | — |

[Download (CSV)](../../pages/research/altair-tradingagents/models.csv)

| Model | Days | Active return | Annualized | Tracking error | Information ratio | 95% interval | t-stat | P(IR > 0) | Deflated P(IR > 0) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | 51 | 12.3% | 77% | 16.1% | 3.6 | 0.3 to 7.8 | 1.6 | 94% | 31.0% |
| `glm-5-2` | 68 | 5.3% | 21% | 7.9% | 2.4 | −0.2 to 5.2 | 1.3 | 90% | 11.2% |
| `gemini-3-8-flash-high` | 25 | 5.2% | 66% | 15.7% | 3.3 | −3.6 to 9.6 | 1.0 | 87% | 31.2% |
| `gpt-6-sol` | 21 | 3.7% | 55% | 4.3% | 10.3 | 4.6 to 21.4 | 3.0 | 100% | 93.5% |
| `gpt-6-astra` | 61 | 3.5% | 15% | 8.1% | 1.8 | −2.1 to 5.5 | 0.9 | 81% | 6.9% |
| `gemini-3-5-flash` | 37 | 3.4% | 26% | 7.3% | 3.2 | −0.6 to 7.2 | 1.2 | 89% | 27.2% |
| `claude-opus-4-8` | 39 | 3.1% | 22% | 15.1% | 1.4 | −4.0 to 6.2 | 0.5 | 71% | 8.9% |
| `gemini-3-8-flash` | 38 | 2.7% | 19% | 7.8% | 2.3 | −2.4 to 6.8 | 0.9 | 82% | 16.7% |
| `gemini-4-argon` | 26 | 0.8% | 8% | 15.3% | 0.6 | −4.8 to 6.1 | 0.2 | 57% | 9.0% |
| `gpt-5-5` | 55 | 0.6% | 3% | 8.0% | 0.4 | −4.1 to 4.6 | 0.2 | 57% | 2.1% |
| `claude-opus-5` | 41 | −1.5% | −9% | 4.5% | −2.0 | −5.7 to 1.4 | −0.8 | 22% | 0.4% |
| `gpt-5-6-sol` | 45 | −2.0% | −11% | 5.8% | −2.0 | −6.6 to 2.0 | −0.8 | 22% | 0.4% |

- **`claude-opus-5-5` is the strongest single model, and still not significant after deflation.** Its information ratio of 3.6 has an interval that just excludes zero, but its deflated probability is 31%.
- **`gpt-6-sol`'s 10.3 is one date.** It published once, so its 21-day book is a single bet.
- **`gpt-5-5`'s 33.6% equal-weight return disappears under the cap.** It came from the same long CRDO position, held at 62% of the book while it had one or two positions open; capped, the book made 0.6%.
- **Against SPY, bearish books look better than they were.** From July 2 to December 4 the covered stocks fell 10.9% while SPY fell 2.3%, and 54% of all calls were Underweight or Sell, so every table here ranks against the covered stocks.

## Model head-to-head on the same calls

Pairs of models with shared calls on at least two dates. [Download every pair (CSV)](../../pages/research/altair-tradingagents/head_to_head.csv)

| Model A | Model B | Shared calls | Dates | A alpha | B alpha | A right when they disagreed | 95% interval of A − B |
|---|---|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | `gpt-6-astra` | 333 | 10 | 2.09% | 2.88% | 73 of 148 | −3.11% to 0.55% |
| `claude-opus-5-5` | `gemini-4-argon` | 100 | 2 | 2.74% | 1.47% | 35 of 68 | −0.02% to 2.54% |
| `gemini-4-argon` | `gpt-6-astra` | 100 | 2 | 1.50% | 2.06% | 29 of 57 | −1.35% to 0.23% |
| `claude-opus-5-5` | `gemini-3-8-flash-high` | 85 | 2 | 6.43% | 2.47% | 26 of 48 | 0.68% to 8.63% |
| `claude-opus-5-5` | `gemini-3-8-flash` | 82 | 4 | 2.27% | 0.92% | 16 of 33 | −1.20% to 4.60% |
| `gemini-3-8-flash` | `gpt-6-astra` | 78 | 5 | −0.16% | 3.39% | 16 of 42 | −6.30% to 0.29% |
| `claude-opus-5` | `gpt-5-6-sol` | 70 | 5 | 0.24% | −2.24% | 21 of 34 | 0.75% to 4.15% |
| `gemini-3-5-flash` | `gpt-5-5` | 68 | 6 | 3.33% | 1.81% | 18 of 34 | −1.23% to 4.14% |

`claude-opus-5-5` and `gpt-6-astra`, the two models publishing most since September, disagreed on 148 calls and each was right about half the time.

## Price targets

Targets ranked stocks about as well as ratings did, but they were too high in a falling market: `gemini-3-8-flash-high` and `gemini-4-argon` averaged targets about 6% above the price while their stocks fell 13.5% and 10.5% over 21 days. [Download (CSV)](../../pages/research/altair-tradingagents/targets.csv)

| Model | Calls | Mean target uplift | Realized 21d return | Uplift rank correlation |
|---|---:|---:|---:|---:|
| `claude-opus-5` | 74 | 1.6% | 4.9% | −0.01 |
| `claude-opus-5-5` | 333 | −2.4% | −11.2% | 0.22 |
| `gemini-3-5-flash` | 96 | 7.8% | 2.2% | 0.34 |
| `gemini-3-8-flash` | 61 | 0.3% | −9.5% | 0.06 |
| `gemini-3-8-flash-high` | 110 | 5.8% | −13.5% | 0.20 |
| `gemini-4-argon` | 100 | 6.2% | −10.5% | 0.18 |
| `glm-5-2` | 107 | −1.7% | 1.7% | 0.18 |
| `gpt-5-5` | 201 | 1.6% | −0.4% | 0.24 |
| `gpt-5-6-sol` | 85 | −1.7% | 5.1% | −0.07 |
| `gpt-6-astra` | 324 | −6.1% | −9.8% | 0.18 |
| `gpt-6-sol` | 63 | −5.1% | −11.5% | 0.40 |

## What the columns mean

All book figures are for the capped book unless a column says otherwise. Daily returns are compounded over the book's days, from its first to its last day with a position.

**Results**

| Column | Definition | How to read it |
|---|---|---|
| Book days | First and last trading day with a position. | Different rows cover different months. |
| Active return | Compounded daily return against the universe. | The stock-picking return, as a share of equity. |
| Information ratio | Mean ÷ standard deviation of daily active returns, × √252. | Active return per unit of active risk. |
| Since Jul 2 | Active return over the days every current family was publishing. | The only like-for-like book comparison. |
| Equal weight | The same book with all equity split across open positions, however few. | Shows how much a thin book depends on single positions. |
| Per-call 21d alpha | Mean over every directional call of side × (stock's 21-day return − universe's return over the same days). | The average edge of one rating, independent of sizing. |
| Biggest trade's share | The largest trade's points ÷ the book's total points; — when the book lost money. | Above 50% means one trade made the result. |

**Active return**

| Column | Definition | How to read it |
|---|---|---|
| Annualized | (1 + active return)^(252 ÷ days) − 1. | Extrapolates months to a year; noisy for short books. |
| Tracking error | Standard deviation of daily active returns × √252. | How far the book strays from the universe in a year. |
| 95% interval | 2.5th and 97.5th percentiles of the information ratio in 2,000 circular block-bootstrap resamples of the daily active returns, in 5-day blocks. | If it includes zero, the ratio is not distinguishable from zero. |
| t-stat | Mean daily active return ÷ its standard error. | About 2 or more is conventionally significant. |
| P(IR > 0) | Probabilistic Sharpe ratio (Bailey and López de Prado, 2012): the probability the true ratio is above zero, allowing for the sample's length, skew and kurtosis. | |
| Deflated P(IR > 0) | The same probability against the best ratio expected by chance among the 16 books tested (Bailey and López de Prado, 2014). | Above 95% would survive the search; no book here does, the closest being a one-date book at 93%. |

**Risk**

| Column | Definition | How to read it |
|---|---|---|
| Max drawdown | Largest fall of cumulative active return from a peak. | The worst loss an investor would have sat through. |
| Longest drawdown | Most consecutive days below a previous peak. | How long the worst losing spell lasted. |
| Calmar | Annualized ÷ max drawdown. | Return per unit of worst loss. |
| Sortino | Mean daily active return ÷ root mean square of the negative ones, × √252. | Like the information ratio, but penalizes only losses. |
| Daily VaR 95% | The 5th-percentile daily active return, as a loss. | On 1 day in 20 the book lost at least this much. |
| Daily CVaR 95% | The mean of the worst 5% of daily active returns, as a loss. | The average loss on those days. |
| Skew | Third standardized moment of daily active returns. | Positive means larger up days than down days. |
| Excess kurtosis | Fourth standardized moment − 3. | Above 0 means more extreme days than a normal distribution. |
| Up days | Share of days with a positive active return. | |

**Market exposure**

| Column | Definition | How to read it |
|---|---|---|
| Unhedged return | Compounded daily return of the long/short book alone; cash earns nothing. | What the book made in money. |
| Beta to SPY | Slope of the unhedged book's daily return on SPY's. | Negative means it rose when the market fell. |
| Alpha vs SPY a year | Intercept of that regression × 252. | Return not explained by the market. |
| Alpha t-stat | Intercept ÷ its standard error. | |
| Correlation to SPY | Correlation of the unhedged book's daily return with SPY's. | |
| Gross exposure | Average of long plus short weights at the open. | 60% means 40% of equity was idle on average. |
| Net exposure | Average of long minus short weights at the open. | Negative means net short. |

**Trading**

| Column | Definition | How to read it |
|---|---|---|
| Trades | Positions opened; a trade runs until its side changes or it closes. | |
| Hit rate | Share of trades whose compounded return against the universe was positive. | |
| Payoff ratio | Average winning trade ÷ average losing trade, against the universe. | Above 1 means winners were bigger than losers. |
| Expectancy per trade | Average trade return against the universe. | |
| Profit factor | Sum of winning trades' points ÷ sum of losing trades' points. | Above 1 makes money. |
| Long points, short points | Points made by long and by short trades; they add up to the book's total. | Where the return came from. |
| Median hold (days) | Median number of sessions a trade was open. | |
| Turnover / year | Traded value per year as a multiple of equity: entries, exits and daily resizing. | |
| After 10 bp a side | Active return after 0.10% of every traded dollar. | A realistic cost for liquid US stocks; borrow fees are not included. |
| Break-even cost | Sum of daily active returns ÷ total traded value. | The cost per side at which the edge would disappear. |
| A day late | Active return with every rating entered one trading day later. | Close to the main result means the edge does not depend on the first session. |

**Signal quality**

| Column | Definition | How to read it |
|---|---|---|
| Calls, dates | Directional calls with 21 trading days of prices after entry, and their analysis dates. | |
| 95% interval | Range of the per-call alpha in 2,000 resamples of whole analysis dates. | Above zero means the calls carried information. |
| Hit rate | Share of calls that beat the universe over 21 days. | |
| Mean IC | Spearman correlation of ratings (−2 Sell … +2 Buy) with the next 21 days' return against the universe, on each date with at least 8 rated tickers, averaged. | 0.05 to 0.10 is typical of useful stock signals. |
| IC IR | Mean IC ÷ its standard deviation across dates. | How consistent the ranking was. |
| IC t-stat | IC IR × √(dates). | |
| Dates with IC > 0 | Share of dates on which the ratings ranked stocks in the right direction. | |

**Per trade** (in the [full report](../../pages/research/altair-tradingagents/report.html) and the trades CSV): raw return is the trade's own compounded return, a fall counting as a gain for a short; vs universe removes the universe's move session by session; points are the trade's contribution to its book, its weight × its return against the universe summed over its sessions.

## The trades

The Claude family made 248 trades, 97 long and 151 short, with a median hold of 5 trading days. MU, ARM, CRDO, NBIS and SPCX added the most, and ALAB, META, GOOGL and PDD cost the most. 200 of its trades ended at an open on a new rating and 48 at a close on the 21-session limit. The [full report](../../pages/research/altair-tradingagents/report.html) lists the best and worst trades, every ticker and every trade of each family and of the three best models, with the model behind each call. [Download every trade (CSV)](../../pages/research/altair-tradingagents/trades.csv)

## Verification

[`verify.py`](../../experiments/altair_tradingagents/verify.py) replays every book from the rules above with a separate implementation: a cash balance and signed share counts, trading at opens and closes, with no code shared with the backtest's book. For all 48 books on this page (16 families and models, each capped, equal weight and a day late) it matched every daily return to within 10⁻⁹, every trade's side, dates and exit session, and the total traded value, and it reproduced the published active returns, unhedged returns, turnover and each model's per-call alpha from prices. A test runs the same comparison on random markets in CI.

## Corrections

An audit on December 7, 2026 found and fixed these execution errors; the figures above include the fixes.

- **Positions kept constant weights between opens**, as if they were rebalanced at every close. They now hold their shares between opens. This moved single days by up to 0.7 percentage points.
- **A position on its 21st session earned the next overnight move when a new rating arrived the next morning.** It now closes at that close, as the rule says. Five GLM trades were affected.
- **Days with nothing held inside a book's life were left out of its statistics.** They now count as flat days: 42 for Claude, between its March–May and June calls, and 4 for Gemini.
- **Positions on their 21st session on the last price date were missing from turnover.**

Over each book's life, Claude's active return moved from 10.1% to 11.2%, GPT's from 4.5% to 5.0%, Gemini's from 4.8% to 5.0% and GLM's from 5.8% to 5.3%. An earlier version of this page also dropped the overnight move whenever a rating was renewed or flipped.

A second audit on January 2, 2027 found two ways the books traded before they could have:

- **202 ratings were traded at an open before their report existed.** Entries used only the analysis date, but some reports were run a day or more later. An entry now also waits for the first open after the run started, taken from the report's folder name and read as Pacific time.
- **One report was written 91 days after its analysis date.** A March 1 rating of MU was run on May 31 and opened Claude's book in March, before any report had been published. Reports written more than three days late are now left out, so every book starts in June.

Claude's active return moved from 11.2% to 13.0% and GPT's from 5.0% to 4.7%; Gemini's and GLM's did not change. The conclusions stand: no family's book is distinguishable from luck.

## Reproduce

```bash
python3 -m experiments.altair_tradingagents.study run       # this page, from the frozen decisions
python3 -m experiments.altair_tradingagents.verify          # independent replay of every book
python3 -m experiments.altair_tradingagents.study refresh   # newer ratings and prices through yesterday
```

`run` replays [`decisions.csv`](../../experiments/altair_tradingagents/decisions.csv), the frozen input of this page, on Yahoo Finance daily bars cached in `data/altair-tradingagents/<end date>/`, writes this page's figures and files, and regenerates every table above. `refresh` first downloads every published decision again through Altair's free public MCP endpoint (`https://altairworld.com/mcp/free`), then runs, rebuilds the page and prints how each result moved; the prose is then updated by hand. Yahoo revises adjusted prices, so a later download can move results slightly.

## Coverage and limits

- **Short and uneven history.** Six months of ratings, and calls on one date move together. Models with one or two dates (`gpt-6-sol`, `gemini-4-argon`, `gemini-3-8-flash-high`) are close to a single bet.
- **One market regime.** Since July the covered stocks fell 10.9% against SPY. A forecaster that is right in a sell-off may not be in a rally.
- **Idealized execution.** Fills at the exact open and close, free borrowing and no market impact. The cost and one-day-late columns bound how much that matters.
- **Which model is a family's frontier.** The version number decides, then the reasoning effort (`gemini-3-8-flash-high` over `gemini-3-8-flash`). Claude's Opus and Fable lines share version numbers, so `claude-opus-5-5` outranks `claude-fable-5-1`; Fable models made 65 of Claude's 1,062 calls.
- **Same-day reruns.** No model published twice for one ticker and date in this data; the loader keeps the first if one does. `gpt-5.5` is merged into `gpt-5-5` and `fable-5-2` into `claude-fable-5-2`.

The ratings are AI-generated research published for testing and information only; this study is not financial or investment advice.
