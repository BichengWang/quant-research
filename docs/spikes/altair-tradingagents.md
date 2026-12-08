# Which TradingAgents model picks stocks best?

**Treat each AI lab as one forecaster that always uses its newest model, and Claude did best, but not by a margin the data can confirm.** Each family traded every rating its frontier model published on [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/), long for Overweight and short for Underweight, with at most 5% of the book in one stock. Measured against the equal-weight average of the covered stocks, the Claude family's book made 12.4% from July 2 to December 4, 2026, when all three current families were publishing, against 3.0% for Gemini and 1.5% for GPT. Rated call by call on the same ticker and date, though, no family beat another: Claude and GPT averaged 2.54% and 2.44% over 21 days on 522 shared calls, a difference whose 95% interval runs from −1.38% to +1.19%. Among single models, `claude-opus-5-5` had the best book, 9.5% over 51 trading days. The test covers 2,797 ratings by 22 models on 80 tickers from March 1 to December 3, 2026, and was not registered in advance.

![Cumulative return of each family's capped book against the equal-weight universe.](../../pages/research/altair-tradingagents/families.svg)

## Results by model family

Each family is one forecaster: its book trades the newest rating any of its models published for a ticker, and when two of its models rated one ticker on the same date, the higher version's call counts (45 calls were replaced this way). "Since Jul 2" covers the days all three current families were publishing. Per-call alpha and rank correlation use 21-day holds, and the interval resamples analysis dates. [Download every family metric (CSV)](../../pages/research/altair-tradingagents/families.csv)

| Family | Book days | Capped vs universe | Sharpe | Since Jul 2 | Equal weight vs universe | Per-call 21d alpha | 95% interval | Rank correlation | Trades | Biggest trade's share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude` | Mar 2 – Dec 4 | 8.1% | 1.1 | 12.4% | −4.9% | 3.36% | 1.61% to 5.12% | 0.16 | 257 | 17% |
| `glm` | Jun 23 – Oct 8 | 4.9% | 2.2 | – | 9.4% | 3.60% | −0.47% to 7.70% | 0.19 | 41 | 32% |
| `gemini` | Jul 2 – Dec 4 | 3.0% | 0.8 | 3.0% | 17.7% | 1.97% | 0.57% to 3.73% | 0.17 | 153 | 37% |
| `gpt` | Jun 2 – Dec 4 | 2.7% | 0.8 | 1.5% | 26.1% | 2.52% | 1.51% to 3.57% | 0.15 | 164 | 74% |

- **Claude leads on books, not on calls.** Its per-call alpha (3.36%) is above GPT's (2.52%) and Gemini's (1.97%), but the intervals overlap, and the head-to-head below shows no difference on shared calls.
- **Claude's lead comes from two models.** Of its book's 8.2 points, `claude-opus-5-5` added 8.3 and `claude-opus-4-8` 3.2, while `claude-opus-4-7` (March to May) lost 2.1 and `claude-opus-5` lost 1.7.
- **Equal weighting rewards luck.** Splitting the book evenly across open positions put 62% of GPT's book in one long CRDO position in June and all of Gemini's in one short NVDA position in the last week, so those books made 26.1% and 17.7%, mostly from one trade each. The 5% cap keeps the rest in cash instead. GPT's capped book still rests on one trade, a short in YINN.
- **GLM stopped publishing in October** and has no "since Jul 2" figure.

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
| `claude-opus-5-5` | Sep 24 – Dec 4 | 9.5% | 3.3 | 10.4% | 3.85% | 1.12% to 6.23% | 0.17 | 168 | 15% |
| `gemini-3-8-flash-high` | Oct 5 – Nov 6 | 4.9% | 3.2 | 4.9% | 2.60% | −0.02% to 5.91% | 0.15 | 75 | 19% |
| `glm-5-2` | Jun 23 – Sep 28 | 4.9% | 2.3 | 10.4% | 3.58% | −0.42% to 7.68% | 0.19 | 40 | 33% |
| `gemini-3-5-flash` | Jul 2 – Aug 24 | 4.0% | 4.1 | 10.9% | 3.21% | 0.05% to 6.55% | 0.38 | 23 | 31% |
| `gpt-6-sol` | Oct 5 – Nov 2 | 3.8% | 10.5 | 3.8% | 3.36% | one date | 0.09 | 57 | 23% |
| `gpt-6-astra` | Sep 10 – Dec 4 | 2.2% | 1.1 | 1.5% | 2.53% | 1.57% to 3.69% | 0.16 | 72 | 35% |
| `gemini-3-8-flash` | Sep 10 – Nov 2 | 2.2% | 1.9 | 1.1% | 0.61% | −1.61% to 3.36% | 0.04 | 48 | 51% |
| `claude-opus-4-8` | Jun 2 – Jul 28 | 1.9% | 1.0 | 6.8% | 5.01% | 2.37% to 9.05% | 0.21 | 38 | 61% |
| `gemini-4-argon` | Oct 15 – Nov 19 | −0.2% | 0.0 | −0.2% | 1.47% | 0.76% to 2.19% | 0.09 | 65 | — |
| `gpt-5-5` | Jun 2 – Aug 19 | −0.2% | −0.1 | 19.9% | 4.00% | 1.61% to 6.54% | 0.22 | 51 | — |
| `claude-opus-5` | Aug 10 – Oct 6 | −1.5% | −2.0 | −3.4% | −0.01% | −2.24% to 1.32% | 0.00 | 29 | — |
| `gpt-5-6-sol` | Aug 3 – Oct 5 | −2.4% | −2.5 | −5.6% | −2.57% | −6.26% to 1.53% | −0.06 | 19 | — |

- **`claude-opus-5-5` is the only model whose book is large and broad.** Its 168 trades held about 3% each, and its biggest trade made 15% of the total.
- **`gpt-5-5`'s 19.9% equal-weight return disappears under the cap.** It came from the same long CRDO position, held at 62% of the book while it had one or two positions open.
- **Against SPY, bearish books look better than they were.** From July 2 to December 4 the covered stocks fell 10.9% while SPY fell 2.3%, and 54% of all calls were Underweight or Sell. Shorting nearly everything beat SPY without picking stocks, so every table here ranks against the covered stocks.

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

## How the backtest trades

1. **Tickers.** Each book trades every ticker its model or family rated; none were picked by hand.
2. **Direction.** Overweight or Buy is long, Underweight or Sell is short, and Hold is flat, closing any open position.
3. **Entry.** At the open of the first trading day after the analysis date.
4. **Exit.** At the close of the last day held: when the same model or family flips the rating or moves it to Hold, 21 trading days after its last rating in the same direction, or on the last price date.
5. **Allocation.** The capped book gives each open position 1/N of capital but never more than 5%, leaving the rest in cash; with 20 or more positions open it equals the equal-weight book. Rebalanced daily. The reports' targets, confidence and sizing are not used.
6. **Costs.** None, including short-borrow fees.

The per-call test scores every directional call on its own, held exactly 10 or 21 trading days from the same entry, whether or not a later rating replaced it.

## What the columns mean

| Column | Meaning |
|---|---|
| Capped vs universe | Compounded return of the capped book when each position earns its side × (stock's daily return − universe's daily return). Not annualized; covers that book's own days. |
| Sharpe | Mean ÷ standard deviation of the capped book's daily returns × √252. Short windows make it noisy. |
| Since | The capped book over the days every current family was publishing. |
| Equal weight vs universe | The same book with the whole capital split across open positions, however few. |
| Per-call 21d alpha | Average of side × (stock's 21-day return − universe's return over the same days) over every directional call. |
| Rank correlation | Spearman correlation of the ratings (−2 for Sell to +2 for Buy) with the next 21 days' return against the universe, on each date with at least 8 rated tickers, averaged over dates. |
| Biggest trade's share | The largest single trade's contribution as a share of the capped book's total; — when the book lost money. |

The universe is the equal-weight average of the 79 covered tickers other than SPY.

## The trades

The Claude family made 257 trades, 99 long and 158 short, with a median hold of 5 trading days. Its shorts made the gains (8.4 points; its longs lost 0.2). MU, CRDO, ARM, NBIS and YINN added the most, and ALAB, META, PDD and INTC cost the most. The [full report](../../pages/research/altair-tradingagents/report.html) lists the best and worst trades, every ticker and every trade of each family and of the three best models, with the model behind each call. [Download every trade (CSV)](../../pages/research/altair-tradingagents/trades.csv)

## Reproduce

```bash
python3 -m experiments.altair_tradingagents.study run       # this page, from the frozen decisions
python3 -m experiments.altair_tradingagents.study refresh   # newer ratings and prices through yesterday
```

`run` replays [`decisions.csv`](../../experiments/altair_tradingagents/decisions.csv), the frozen input of this page, on Yahoo Finance daily bars cached in `data/altair-tradingagents/<end date>/`, writes this page's figures and files, and regenerates every table above. `refresh` first downloads every published decision again through Altair's free public MCP endpoint (`https://altairworld.com/mcp/free`), then runs, rebuilds the page and prints how each result moved; the prose is then updated by hand. Yahoo revises adjusted prices, so a later download can move results slightly.

## Coverage and limits

- **Short and uneven history.** Nine months of ratings, and calls on one date move together. Models with one or two dates (`gpt-6-sol`, `gemini-4-argon`, `gemini-3-8-flash-high`) are close to a single bet.
- **One market regime.** Since July the covered stocks fell 10.9% against SPY. A forecaster that is right in a sell-off may not be in a rally.
- **Which model is a family's frontier.** The version number decides, then the reasoning effort (`gemini-3-8-flash-high` over `gemini-3-8-flash`). Claude's Opus and Fable lines share version numbers, so `claude-opus-5-5` outranks `claude-fable-5-1`; Fable models made 65 of Claude's 1,095 calls.
- **Same-day reruns.** When a model published twice for one ticker and date, the first decision the server lists is used. `gpt-5.5` is merged into `gpt-5-5` and `fable-5-2` into `claude-fable-5-2`.
- **No costs**, borrow fees or capacity limits.

The ratings are AI-generated research published for testing and information only; this study is not financial or investment advice.
