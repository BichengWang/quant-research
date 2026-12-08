# Which TradingAgents model picks stocks best?

**Treat each AI lab as one forecaster that always uses its newest model, and Claude did best, but not by a margin the data can confirm.** Each family traded every rating its frontier model published on [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/), long for Overweight and short for Underweight, with at most 5% of capital in one stock, and was measured against the equal-weight average of the covered stocks. From July 2 to December 4, 2026, when all three current families were publishing, the Claude family's book gained 13.7% on that benchmark, Gemini's 4.8% and GPT's 1.6%. Risk-adjusted they were alike (Sharpe ratios of 1.2 to 1.3 over each family's own months), and rated call by call on the same ticker and date no family beat another: Claude and GPT averaged 2.54% and 2.44% over 21 days on 522 shared calls, a difference whose 95% interval runs from −1.38% to +1.19%. Every family kept most of its gain after trading costs of 10 basis points a side and after trading a day late. The test covers 2,797 ratings by 22 models on 80 tickers from March 1 to December 3, 2026, and was not registered in advance.

![Cumulative return of each family's capped book against the equal-weight universe.](../../pages/research/altair-tradingagents/families.svg)

## How the strategy trades

Every book follows the same rules, written so that it could be run by hand from the published reports.

| Step | Rule |
|---|---|
| Signal | A report's rating: Overweight or Buy means long, Underweight or Sell means short, Hold means no position. Each report carries an analysis date, which can fall on a weekend; the report can be published after that day's close. |
| Entry | Market-on-open on the first trading day after the analysis date, the first price at which the rating could have been traded. |
| Sizing | At every open, each open position gets 1/N of capital, where N is the number of positions or 20, whichever is larger. No position exceeds 5%; with fewer than 20 positions the rest stays in cash. Longs and shorts are sized alike. |
| Rebalancing | Daily at the open: new positions are bought or sold short, closed ones exit, and survivors are resized to the new 1/N. |
| Renewal | A new rating for a ticker replaces the old one at the next open. The same direction keeps the position and restarts its clock; the other direction reverses it at that open; Hold closes it at that open. |
| Time exit | A position whose last rating in its direction is 21 trading sessions old closes market-on-close on its 21st session. |
| Prices | Yahoo Finance daily opens and closes, adjusted for splits and dividends. Fills are exactly at the open or close: no spread, slippage or market impact. |
| Shorts | Always borrowable, with no borrow fee; short proceeds and idle cash earn nothing. |
| Costs | None in the main figures; the trading table also shows the book after 10 basis points per side on every traded dollar. |
| Benchmark | Results "vs universe" measure each position against an equal and opposite position in the equal-weight basket of the 79 covered stocks other than SPY, session by session: overnight (close to open) and intraday (open to close). That is the stock-picking part of the return, with the group's moves removed. "Unhedged" is the long/short book alone. |

For example, a book holding 12 positions puts 5% in each and keeps 40% in cash; with 30 positions each gets 3.3%. When a ticker's rating flips from Overweight to Underweight, the long earns the overnight move into the next open, is sold there and replaced by a short at the same price.

The per-call test is separate: it scores every directional call on its own, entered at the same open and held exactly 10 or 21 trading days, whether or not a later rating replaced it.

## Results by model family

Each family is one forecaster: its book trades the newest rating any of its models published for a ticker, and when two of its models rated one ticker on the same date, the higher version's call counts (45 calls were replaced this way). "Since Jul 2" covers the days all three current families were publishing. [Download every family metric (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Book days | Capped vs universe | Sharpe | Since Jul 2 | Equal weight vs universe | Per-call 21d alpha | 95% interval | Rank correlation | Trades | Biggest trade's share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | Mar 2 – Dec 4 | 10.1% | 1.2 | 13.7% | −1.8% | 3.36% | 1.61% to 5.12% | 0.16 | 257 | 13% |
| `glm` | Jun 23 – Oct 8 | 5.8% | 2.5 | – | 12.0% | 3.60% | −0.47% to 7.70% | 0.19 | 41 | 35% |
| `gemini` | Jul 2 – Dec 4 | 4.8% | 1.3 | 4.8% | 18.9% | 1.97% | 0.57% to 3.73% | 0.17 | 153 | 22% |
| `gpt` | Jun 2 – Dec 4 | 4.5% | 1.2 | 1.6% | 43.0% | 2.52% | 1.51% to 3.57% | 0.15 | 164 | 35% |

- **Claude leads on books, not on calls.** Its per-call alpha (3.36%) is above GPT's (2.52%) and Gemini's (1.97%), but the intervals overlap, and the head-to-head below shows no difference on shared calls.
- **Claude's lead comes from two models.** Of its book's 10.1 points, `claude-opus-5-5` added 9.3 and `claude-opus-4-8` 3.7, while `claude-opus-4-7` (March to May) lost 2.0 and `claude-opus-5` lost 1.2.
- **Equal weighting rewards luck.** Splitting the whole book across however few positions are open put 62% of GPT's book in one long CRDO position in June and all of Gemini's in one short NVDA position in the last week. Those single trades made 24.7 of GPT's 38.4 points and 10.1 of Gemini's 18.2, which is why their equal-weight returns (43.0% and 18.9%) dwarf their capped ones.
- **GLM stopped publishing in October** and has no "since Jul 2" figure.

### Return and risk

The capped book of each family over its own days. [Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Book days | Return vs universe | Annualized | Volatility | Sharpe | Sortino | Max drawdown | Calmar | Up days | Unhedged return | Beta to SPY |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 152 | 10.1% | 17% | 14% | 1.2 | 1.9 | 6.6% | 2.6 | 51% | 22.8% | −1.26 |
| `glm` | 76 | 5.8% | 20% | 8% | 2.5 | 4.2 | 1.4% | 14.8 | 53% | 4.8% | −0.17 |
| `gemini` | 105 | 4.8% | 12% | 9% | 1.3 | 1.9 | 3.7% | 3.3 | 52% | 3.5% | −0.02 |
| `gpt` | 130 | 4.5% | 9% | 7% | 1.2 | 1.9 | 4.7% | 1.9 | 55% | 11.6% | −1.18 |

- **Claude took more risk for its return.** Its volatility (13.6% a year) and worst drawdown (6.6%) are the largest; per unit of risk, Claude, GPT and Gemini are within 0.1 of a Sharpe ratio of each other.
- **Claude's and GPT's money came partly from being short a falling group.** Unhedged, their books made 22.8% and 11.6%, with betas to SPY of about −1.2: on average they were 21% and 41% net short. Gemini was 17% net long, with a beta near zero.
- **Annualized figures extrapolate months.** Family books ran 76 to 152 trading days and model books as few as 21, so a short run compounds to a large yearly figure; read them only alongside the days column.

### Trading

[Download (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Trades | Trades beating universe | Profit factor | Median hold (days) | Positions | Gross exposure | Net exposure | Turnover / year | After 10 bp a side | Break-even cost | A day late |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | 257 | 46% | 1.42 | 5 | 17 | 61% | −21% | 32× | 8.0% | 53 bp | 9.5% |
| `glm` | 41 | 56% | 2.66 | 6 | 8 | 38% | −2% | 13× | 5.3% | 140 bp | 5.7% |
| `gemini` | 153 | 47% | 1.32 | 13 | 25 | 61% | 17% | 23× | 3.8% | 51 bp | 5.2% |
| `gpt` | 164 | 51% | 1.24 | 11 | 25 | 62% | −41% | 22× | 3.3% | 41 bp | 3.6% |

- **Fewer than half of Claude's trades beat the universe (46%).** It won by making more on its winners than it lost on its losers: a profit factor of 1.42.
- **Costs would not erase the edge.** At 10 basis points a side every family keeps most of its return (Claude 8.0% of 10.1%), and each family's break-even cost, 41 to 140 basis points a side, is far above what liquid US stocks cost to trade. Short-borrow fees, not modeled, would cut more from the net-short Claude and GPT books.
- **The edge is not in the first session.** Entering every rating a day later leaves each family within a point of its result (Claude 9.5% against 10.1%).
- **Claude traded the most:** 32 times its capital a year, against about 22 times for GPT and Gemini, because its ratings changed more often. 204 of its 257 trades ended at an open on a new rating, 53 at a close on the 21-session limit.

The models behind each family, with the dates their calls were used: [download (CSV)](../../pages/research/altair-tradingagents/family_models.csv)

| Family | Model | Calls used | Calls |
|---|---|---|---:|
| `claude` | `claude-opus-4-7` | Mar 1 – May 31 | 27 |
| `claude` | `claude-opus-4-8` | Jun 1 – Jun 28 | 195 |
| `claude` | `claude-fable-5` | Jul 7 – Aug 1 | 41 |
| `claude` | `claude-opus-5` | Aug 7 – Sep 4 | 74 |
| `claude` | `claude-opus-5-5` | Sep 23 – Dec 3 | 734 |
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
| `claude` | `gpt` | 522 | 22 | 2.54% | 2.44% | 126 of 230 | −1.38% to 1.19% |
| `gemini` | `gpt` | 441 | 20 | 1.76% | 2.01% | 123 of 238 | −1.85% to 1.59% |
| `claude` | `gemini` | 332 | 14 | 2.12% | 1.59% | 93 of 194 | −1.28% to 2.59% |
| `glm` | `gpt` | 109 | 9 | 2.34% | −0.03% | 35 of 57 | 0.01% to 4.60% |
| `claude` | `glm` | 81 | 6 | 0.33% | 0.61% | 22 of 43 | −1.60% to 1.08% |
| `gemini` | `glm` | 71 | 7 | 1.60% | 0.12% | 19 of 34 | −0.98% to 3.58% |

Claude, GPT and Gemini each won about half of their disagreements, and every interval among them includes zero. GLM beat GPT on 109 shared calls over nine dates, with an interval that barely excludes zero.

## Results by model

The same tests on each model alone, for models with at least 40 directional calls. Rows compare different months, so most of the spread between them is the market of those months. [Download every model metric (CSV)](../../pages/research/altair-tradingagents/models.csv)

| Model | Book days | Capped vs universe | Sharpe | Equal weight vs universe | Per-call 21d alpha | 95% interval | Rank correlation | Trades | Biggest trade's share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | Sep 24 – Dec 4 | 10.3% | 3.0 | 11.3% | 3.85% | 1.12% to 6.23% | 0.17 | 168 | 13% |
| `glm-5-2` | Jun 23 – Sep 28 | 5.7% | 2.6 | 12.1% | 3.58% | −0.42% to 7.68% | 0.19 | 40 | 35% |
| `gemini-3-8-flash-high` | Oct 5 – Nov 6 | 5.0% | 3.2 | 5.0% | 2.60% | −0.02% to 5.91% | 0.15 | 75 | 18% |
| `gpt-6-sol` | Oct 5 – Nov 2 | 3.8% | 10.5 | 3.8% | 3.36% | one date | 0.09 | 57 | 23% |
| `gpt-6-astra` | Sep 10 – Dec 4 | 3.6% | 1.7 | 2.5% | 2.53% | 1.57% to 3.69% | 0.16 | 72 | 30% |
| `gemini-3-5-flash` | Jul 2 – Aug 24 | 3.5% | 3.3 | 8.8% | 3.21% | 0.05% to 6.55% | 0.38 | 23 | 32% |
| `claude-opus-4-8` | Jun 2 – Jul 28 | 2.9% | 1.3 | 9.1% | 5.01% | 2.37% to 9.05% | 0.21 | 38 | 42% |
| `gemini-3-8-flash` | Sep 10 – Nov 2 | 2.7% | 2.3 | 2.0% | 0.61% | −1.61% to 3.36% | 0.04 | 48 | 43% |
| `gpt-5-5` | Jun 2 – Aug 19 | 0.6% | 0.4 | 34.0% | 4.00% | 1.61% to 6.54% | 0.22 | 51 | over 100% |
| `gemini-4-argon` | Oct 15 – Nov 19 | 0.6% | 0.4 | 0.6% | 1.47% | 0.76% to 2.19% | 0.09 | 65 | over 100% |
| `claude-opus-5` | Aug 10 – Oct 6 | −1.5% | −2.0 | −3.3% | −0.01% | −2.24% to 1.32% | 0.00 | 29 | — |
| `gpt-5-6-sol` | Aug 3 – Oct 5 | −2.1% | −2.0 | −4.6% | −2.57% | −6.26% to 1.53% | −0.06 | 19 | — |

- **`claude-opus-5-5` is the only model whose book is large and broad.** Its 168 trades held about 3% each, and its biggest trade made 13% of the total.
- **`gpt-5-5`'s 34.0% equal-weight return disappears under the cap.** It came from the same long CRDO position, held at 62% of the book while it had one or two positions open; capped, the book made 0.6%.
- **Against SPY, bearish books look better than they were.** From July 2 to December 4 the covered stocks fell 10.9% while SPY fell 2.3%, and 54% of all calls were Underweight or Sell. Shorting nearly everything beat SPY without picking stocks, so every table here ranks against the covered stocks.

### Return and risk

[Download (CSV)](../../pages/research/altair-tradingagents/models.csv)

| Model | Book days | Return vs universe | Annualized | Volatility | Sharpe | Sortino | Max drawdown | Calmar | Up days | Unhedged return | Beta to SPY |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | 51 | 10.3% | 63% | 17% | 3.0 | 4.6 | 3.7% | 16.8 | 63% | 22.9% | −2.06 |
| `glm-5-2` | 68 | 5.7% | 23% | 8% | 2.6 | 4.4 | 1.4% | 16.5 | 51% | 4.7% | −0.17 |
| `gemini-3-8-flash-high` | 25 | 5.0% | 64% | 16% | 3.2 | 6.5 | 3.4% | 19.0 | 44% | 2.8% | −0.33 |
| `gpt-6-sol` | 21 | 3.8% | 57% | 4% | 10.5 | 29.4 | 0.7% | 86.3 | 76% | 14.8% | −2.31 |
| `gpt-6-astra` | 61 | 3.6% | 16% | 9% | 1.7 | 2.9 | 3.1% | 5.1 | 49% | 13.1% | −1.85 |
| `gemini-3-5-flash` | 37 | 3.5% | 26% | 7% | 3.3 | 5.8 | 1.1% | 23.3 | 59% | 6.2% | 0.61 |
| `claude-opus-4-8` | 39 | 2.9% | 20% | 15% | 1.3 | 2.1 | 5.1% | 3.9 | 51% | 2.2% | −0.39 |
| `gemini-3-8-flash` | 38 | 2.7% | 20% | 8% | 2.3 | 4.0 | 1.6% | 12.5 | 53% | 2.2% | −0.53 |
| `gpt-5-5` | 55 | 0.6% | 3% | 8% | 0.4 | 0.6 | 4.0% | 0.7 | 56% | 0.2% | 0.20 |
| `gemini-4-argon` | 26 | 0.6% | 6% | 15% | 0.4 | 0.7 | 3.7% | 1.5 | 46% | −1.9% | −0.18 |
| `claude-opus-5` | 41 | −1.5% | −9% | 5% | −2.0 | −2.7 | 1.8% | −4.9 | 41% | −1.7% | −0.13 |
| `gpt-5-6-sol` | 45 | −2.1% | −11% | 6% | −2.0 | −2.8 | 3.1% | −3.6 | 42% | −3.7% | −0.36 |

### Trading

[Download (CSV)](../../pages/research/altair-tradingagents/models.csv)

| Model | Trades | Trades beating universe | Profit factor | Median hold (days) | Positions | Gross exposure | Net exposure | Turnover / year | After 10 bp a side | Break-even cost | A day late |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | 168 | 48% | 1.81 | 5 | 33 | 97% | −68% | 54× | 9.1% | 92 bp | 8.1% |
| `glm-5-2` | 40 | 55% | 2.64 | 6 | 8 | 42% | −3% | 14× | 5.3% | 152 bp | 5.9% |
| `gemini-3-8-flash-high` | 75 | 49% | 1.61 | 25 | 61 | 100% | 15% | 18× | 4.8% | 280 bp | 2.7% |
| `gpt-6-sol` | 57 | 51% | 1.57 | 21 | 57 | 100% | −93% | 12× | 3.7% | 375 bp | 3.2% |
| `gpt-6-astra` | 72 | 51% | 1.44 | 40 | 41 | 93% | −90% | 16× | 3.2% | 93 bp | 4.2% |
| `gemini-3-5-flash` | 23 | 57% | 2.46 | 5 | 10 | 49% | 39% | 12× | 3.3% | 197 bp | 3.9% |
| `claude-opus-4-8` | 38 | 45% | 1.60 | 4 | 10 | 52% | 4% | 23× | 2.5% | 87 bp | 4.5% |
| `gemini-3-8-flash` | 48 | 50% | 1.45 | 24 | 25 | 78% | −4% | 18× | 2.5% | 103 bp | 2.2% |
| `gpt-5-5` | 51 | 55% | 1.10 | 3 | 7 | 33% | 14% | 21× | 0.2% | 15 bp | −0.1% |
| `gemini-4-argon` | 65 | 49% | 1.09 | 26 | 50 | 100% | 18% | 16× | 0.4% | 42 bp | 1.5% |
| `claude-opus-5` | 29 | 41% | 0.68 | 5 | 8 | 40% | −4% | 18× | −1.8% | −52 bp | −1.5% |
| `gpt-5-6-sol` | 19 | 37% | 0.61 | 14 | 8 | 39% | −16% | 8× | −2.2% | −138 bp | −1.1% |

`claude-opus-5-5` and `gpt-6-astra` ran the most net-short books (68% and 90% of capital on average), so their unhedged returns and SPY betas of about −2 mostly reflect the falling group they shorted.

## Model head-to-head on the same calls

Pairs of models with shared calls on at least two dates. [Download every pair (CSV)](../../pages/research/altair-tradingagents/head_to_head.csv)

| Model A | Model B | Shared calls | Dates | A alpha | B alpha | A right when they disagreed | 95% interval of A − B |
|---|---|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | `gpt-6-astra` | 333 | 10 | 2.21% | 2.90% | 75 of 148 | −3.03% to 0.64% |
| `claude-opus-5-5` | `gemini-4-argon` | 100 | 2 | 2.74% | 1.47% | 35 of 68 | −0.02% to 2.54% |
| `gemini-4-argon` | `gpt-6-astra` | 100 | 2 | 1.47% | 1.91% | 30 of 57 | −1.11% to 0.23% |
| `claude-opus-5-5` | `gemini-3-8-flash-high` | 85 | 2 | 6.36% | 3.22% | 26 of 48 | −0.70% to 8.63% |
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
| `claude-opus-5-5` | 333 | −2.4% | −11.3% | 0.22 |
| `gemini-3-5-flash` | 96 | 7.8% | 2.2% | 0.34 |
| `gemini-3-8-flash` | 61 | 0.3% | −9.5% | 0.06 |
| `gemini-3-8-flash-high` | 110 | 5.8% | −13.5% | 0.20 |
| `gemini-4-argon` | 100 | 6.2% | −10.5% | 0.18 |
| `glm-5-2` | 107 | −1.7% | 1.7% | 0.18 |
| `gpt-5-5` | 201 | 1.6% | −0.4% | 0.24 |
| `gpt-5-6-sol` | 85 | −1.7% | 5.1% | −0.07 |
| `gpt-6-astra` | 324 | −6.1% | −9.9% | 0.22 |
| `gpt-6-sol` | 63 | −5.1% | −11.5% | 0.40 |

## What the columns mean

All book figures are for the capped book unless a column says otherwise. Returns are simple returns compounded over the book's days, which are the trading days with at least one position.

**Results tables**

| Column | Definition | How to read it |
|---|---|---|
| Book days | First and last trading day with an open position. | Different rows cover different months. |
| Capped vs universe | Compounded daily return of the book against the universe: each day, the sum over positions of weight × side × (stock's return − universe's return), overnight and intraday. | The stock-picking return. 10% means the picks beat their group by 10% of capital. |
| Sharpe | Mean ÷ standard deviation of those daily returns, × √252. | Return per unit of risk. Above 1 is good for a hedged book; short windows inflate it. |
| Since Jul 2 | Capped vs universe over the days every current family was publishing. | The only like-for-like book comparison between families. |
| Equal weight vs universe | The same book with all capital split across open positions, however few. | Shows how much a thin book depends on single positions. |
| Per-call 21d alpha | Mean over every directional call of side × (stock's 21-day return − universe's return over the same days). | The average edge of one rating, independent of sizing. |
| 95% interval | Range of that mean in 2,000 resamples of whole analysis dates. | If it includes zero, the edge is not distinguishable from luck. |
| Rank correlation | Spearman correlation of ratings (−2 Sell … +2 Buy) with the next 21 days' return against the universe, on each date with at least 8 rated tickers, averaged. | 0 is no skill, 1 a perfect ranking; 0.1 to 0.2 is useful for stock signals. |
| Biggest trade's share | The largest single trade's points ÷ the book's total points; — when the book lost money. | Above 50% means one trade made the result. |

**Return and risk**

| Column | Definition | How to read it |
|---|---|---|
| Return vs universe | As "Capped vs universe". | |
| Annualized | (1 + return)^(252 ÷ book days) − 1. | Extrapolates a few months to a year; noisy for short books. |
| Volatility | Standard deviation of daily returns vs universe × √252. | How much the book swings. |
| Sortino | Mean daily return ÷ root mean square of the negative daily returns, × √252. | Like Sharpe, but penalizes only losses. |
| Max drawdown | Largest fall from a peak of the cumulative book vs universe. | The worst loss an investor would have sat through. |
| Calmar | Annualized ÷ max drawdown. | Return per unit of worst loss. |
| Up days | Share of book days with a positive return vs universe. | Above 50% means more good days than bad. |
| Unhedged return | Compounded daily return of the long/short positions alone, without the universe hedge; cash earns nothing. | What the book made in money. |
| Beta to SPY | Covariance of the unhedged book's daily return with SPY's, ÷ SPY's variance. | Negative means the book rose when the market fell. |

**Trading**

| Column | Definition | How to read it |
|---|---|---|
| Trades | Positions opened; a trade runs until its side changes or it closes. | |
| Trades beating universe | Share of trades whose compounded return against the universe was positive. | Hit rate of the trades, not of days. |
| Profit factor | Sum of winning trades' points ÷ sum of losing trades' points. | Above 1 makes money; 1.4 means winners made 40% more than losers lost. |
| Median hold (days) | Median number of sessions a trade was open. | |
| Positions | Average number of open positions. | |
| Gross exposure | Average of the sum of position weights, longs plus shorts. | 60% means 40% of capital was idle on average. |
| Net exposure | Average of long weights minus short weights. | Negative means net short. |
| Turnover / year | Traded value per year as a multiple of capital: entries, exits and daily resizing, both sides counted. | 30× means each dollar of capital traded 30 times a year. |
| After 10 bp a side | Capped vs universe after 0.10% of every traded dollar is deducted each day. | A realistic cost for liquid US stocks; borrow fees are not included. |
| Break-even cost | Sum of daily returns vs universe ÷ total traded value. | The cost per side, in basis points, at which the edge would disappear. |
| A day late | Capped vs universe with every rating entered one trading day later. | Close to the main result means the edge does not depend on the first session. |

**Per trade** (in the [full report](../../pages/research/altair-tradingagents/report.html) and the trades CSV): raw return is the trade's own compounded return, a fall counting as a gain for a short; vs universe removes the universe's move session by session; points are the trade's contribution to its book, its weight × its return against the universe summed over its sessions, so all trades' points add up to the book's total.

## The trades

The Claude family made 257 trades, 99 long and 158 short, with a median hold of 5 trading days. Its shorts made most of the gain (8.9 points; its longs added 1.2). ARM, MU, CRDO, NBIS and SPCX added the most, and ALAB, META, GOOGL and PDD cost the most. The [full report](../../pages/research/altair-tradingagents/report.html) lists the best and worst trades, every ticker and every trade of each family and of the three best models, with the model behind each call. [Download every trade (CSV)](../../pages/research/altair-tradingagents/trades.csv)

## Reproduce

```bash
python3 -m experiments.altair_tradingagents.study run       # this page, from the frozen decisions
python3 -m experiments.altair_tradingagents.study refresh   # newer ratings and prices through yesterday
```

`run` replays [`decisions.csv`](../../experiments/altair_tradingagents/decisions.csv), the frozen input of this page, on Yahoo Finance daily bars cached in `data/altair-tradingagents/<end date>/`, writes this page's figures and files, and regenerates every table above. `refresh` first downloads every published decision again through Altair's free public MCP endpoint (`https://altairworld.com/mcp/free`), then runs, rebuilds the page and prints how each result moved; the prose is then updated by hand. Yahoo revises adjusted prices, so a later download can move results slightly.

## Coverage and limits

- **Short and uneven history.** Nine months of ratings, and calls on one date move together. Models with one or two dates (`gpt-6-sol`, `gemini-4-argon`, `gemini-3-8-flash-high`) are close to a single bet.
- **One market regime.** Since July the covered stocks fell 10.9% against SPY. A forecaster that is right in a sell-off may not be in a rally.
- **Idealized execution.** Fills at the exact open and close, free borrowing and no market impact. The cost and one-day-late columns bound how much that matters.
- **Which model is a family's frontier.** The version number decides, then the reasoning effort (`gemini-3-8-flash-high` over `gemini-3-8-flash`). Claude's Opus and Fable lines share version numbers, so `claude-opus-5-5` outranks `claude-fable-5-1`; Fable models made 65 of Claude's 1,095 calls.
- **Same-day reruns.** When a model published twice for one ticker and date, the first decision the server lists is used. `gpt-5.5` is merged into `gpt-5-5` and `fable-5-2` into `claude-fable-5-2`.

The ratings are AI-generated research published for testing and information only; this study is not financial or investment advice.
