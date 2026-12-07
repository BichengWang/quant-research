# Which TradingAgents model picks stocks best?

**Among the models still publishing, `claude-opus-5-5`: following its ratings beat the equal-weight average of the covered stocks by 10.4% over 51 trading days (September 24 – December 4, 2026), with gains spread over 168 trades.** `gpt-6-astra`, the other model publishing over the same months, made 1.5%. On the 333 calls both models made on the same ticker and date, though, the two were tied: 2.21% against 2.90% average 21-day alpha, with a 95% interval for the difference of −3.03% to +0.64%. Claude's book did better mainly because it rated many stocks Hold and stayed out of them, while `gpt-6-astra` rated almost everything Underweight. `gpt-5-5` had the largest book return, 19.9% in June–August, but 96% of it came from one long CRDO position that held 62% of the book. The test covers 2,797 ratings by 22 model names on 80 tickers from [altairworld.com/TradingAgents](https://altairworld.com/TradingAgents/), March 1 – December 3, 2026, and was not registered in advance.

![Cumulative return of each model's book against the equal-weight universe. Each line covers only the days that model's book held positions.](../../pages/research/altair-tradingagents/curve.svg)

## Results by model

Models with at least 40 directional calls held 10 trading days, sorted by book return against the universe. The universe is the equal-weight average of the 79 covered tickers other than SPY. Per-call alpha and rank correlation use 21-day holds; the interval resamples analysis dates. [Download every metric (CSV)](../../pages/research/altair-tradingagents/models.csv)

| Model | Book days | Book vs universe | Sharpe | Book vs SPY | Per-call 21d alpha | 95% interval | Rank correlation | Trades | Biggest trade's share |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `gpt-5-5` | Jun 2 – Aug 19 | 19.9% | 2.2 | 18.8% | 4.00% | 1.61% to 6.54% | 0.22 | 51 | 96% |
| `gemini-3-5-flash` | Jul 2 – Aug 24 | 10.9% | 4.9 | 11.7% | 3.21% | 0.05% to 6.55% | 0.38 | 23 | 22% |
| `glm-5-2` | Jun 23 – Sep 28 | 10.4% | 2.2 | 9.5% | 3.58% | −0.42% to 7.68% | 0.19 | 40 | 39% |
| `claude-opus-5-5` | Sep 24 – Dec 4 | 10.4% | 3.6 | 16.3% | 3.85% | 1.13% to 6.23% | 0.17 | 168 | 13% |
| `claude-opus-4-8` | Jun 2 – Jul 28 | 6.8% | 1.9 | 7.4% | 5.01% | 2.37% to 9.05% | 0.21 | 38 | 52% |
| `gemini-3-8-flash-high` | Oct 5 – Nov 6 | 4.9% | 3.2 | 3.5% | 2.60% | −0.02% to 5.91% | 0.15 | 75 | 19% |
| `gpt-6-sol` | Oct 5 – Nov 2 | 3.8% | 10.5 | 12.5% | 3.36% | one date | 0.09 | 57 | 23% |
| `gpt-6-astra` | Sep 10 – Dec 4 | 1.5% | 0.8 | 2.3% | 2.53% | 1.57% to 3.69% | 0.16 | 72 | 56% |
| `gemini-3-8-flash` | Sep 10 – Nov 2 | 1.1% | 0.7 | −0.1% | 0.61% | −1.61% to 3.36% | 0.04 | 48 | over 100% |
| `gemini-4-argon` | Oct 15 – Nov 19 | −0.2% | 0.0 | −1.2% | 1.47% | 0.76% to 2.19% | 0.09 | 65 | — |
| `claude-opus-5` | Aug 10 – Oct 6 | −3.4% | −1.7 | −3.4% | −0.01% | −2.24% to 1.32% | 0.00 | 29 | — |
| `gpt-5-6-sol` | Aug 3 – Oct 5 | −5.6% | −2.1 | −8.8% | −2.57% | −6.26% to 1.53% | −0.06 | 19 | — |

- **Book returns compare months, not models.** Each model published in its own window, so most of the spread between rows is the market of those months. Only the head-to-head below compares models on the same calls.
- **Several books rest on one trade.** `gpt-5-5`'s long CRDO position (June 2 – July 1, +18.3%) added 19.3 of its 20.1 points while it was one of one or two open positions. Without it the book made about 0.8%. `claude-opus-4-8`, `gpt-6-astra` and `gemini-3-8-flash` also owe more than half their gains to one trade. `claude-opus-5-5`'s largest trade made 13% of its total.
- **Against SPY, bearish models look better than they were.** From September 24 to December 4 the universe fell 14.0% while SPY fell 4.7%, and Underweight was the most common rating (1,523 of 2,960 decisions). Shorting nearly everything beat SPY without picking stocks, so the table ranks against the universe.
- **Ratings ranked stocks a little.** Within an analysis date, the correlation between a model's ratings and the next 21 days' relative return was 0.15–0.22 for six of the twelve models and 0.38 for `gemini-3-5-flash`, and near zero for `gemini-3-8-flash`, `claude-opus-5` and `gpt-5-6-sol`.

## Head-to-head on the same calls

Pairs of models that rated the same ticker on the same date, scored by 21-day alpha against the universe (Hold counts as zero). The interval is for the difference and resamples analysis dates. [Download every pair (CSV)](../../pages/research/altair-tradingagents/head_to_head.csv)

| Model A | Model B | Shared calls | Dates | A alpha | B alpha | A right when they disagreed | 95% interval of A − B |
|---|---|---:|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | `gpt-6-astra` | 333 | 10 | 2.21% | 2.90% | 75 of 148 | −3.03% to 0.64% |
| `claude-opus-5-5` | `gemini-4-argon` | 100 | 2 | 2.74% | 1.47% | 35 of 68 | −0.02% to 2.54% |
| `claude-opus-5-5` | `gemini-3-8-flash-high` | 85 | 2 | 6.36% | 3.22% | 26 of 48 | −0.70% to 8.63% |
| `claude-opus-5` | `gpt-5-6-sol` | 70 | 5 | 0.24% | −2.24% | 21 of 34 | 0.75% to 4.15% |
| `gemini-3-5-flash` | `gpt-5-5` | 68 | 6 | 3.33% | 1.81% | 18 of 34 | −1.23% to 4.14% |
| `glm-5-2` | `gpt-5-5` | 39 | 3 | 6.43% | 2.77% | 15 of 23 | 0.70% to 7.38% |

No pair of current models separates. `claude-opus-5-5` and `gpt-6-astra` disagreed on 148 calls and each was right about half the time. The two pairs whose intervals exclude zero cover three and five dates.

## Price targets

Targets ranked stocks about as well as ratings did: within a date, the correlation between target uplift and the next 21 days' relative return was 0.22 for both `claude-opus-5-5` and `gpt-6-astra` and 0.24 for `gpt-5-5`. They were too high in a falling market. `gemini-3-8-flash-high` averaged a +5.8% target against a −13.5% 21-day return, and `gemini-4-argon` +6.2% against −10.5%. [Download (CSV)](../../pages/research/altair-tradingagents/targets.csv)

## How the backtest trades

1. **Tickers.** Each model's book trades every ticker that model rated; none were picked by hand.
2. **Direction.** Overweight or Buy is long, Underweight or Sell is short, and Hold is flat, closing any open position.
3. **Entry.** At the open of the first trading day after the analysis date.
4. **Exit.** At the close of the last day held: when the same model flips the rating or moves it to Hold, 21 trading days after its last rating in the same direction, or on December 4, the last price date.
5. **Allocation.** Equal weight across open positions, longs and shorts alike, rebalanced daily. The reports' targets, confidence and sizing are not used.
6. **Costs.** None, including short-borrow fees.

The per-call test scores every directional call on its own, held exactly 10 or 21 trading days from the same entry, whether or not a later rating replaced it.

## What the columns mean

| Column | Meaning |
|---|---|
| Book vs universe | Compounded return of the book when each position earns its side × (stock's daily return − universe's daily return). Not annualized; covers that model's own days. |
| Sharpe | Mean ÷ standard deviation of those daily returns × √252. Windows of 21–68 days make it noisy. |
| Book vs SPY | The same book measured against SPY's daily return. |
| Per-call 21d alpha | Average of side × (stock's 21-day return − universe's return over the same days) over every directional call. |
| Rank correlation | Spearman correlation of the ratings (−2 for Sell to +2 for Buy) with the next 21 days' return against the universe, on each date with at least 8 rated tickers, averaged over dates. |
| Raw return | One trade's own return on the money in it; a falling stock is a gain for a short. |
| vs universe | One trade's return after removing the universe's daily move. |
| Points | One trade's contribution to its book: daily weight × daily return against the universe, summed. A book's trades add up to its total. |

## The trades of `claude-opus-5-5`

The book made 168 trades, 46 long and 122 short, with about 34 positions open at about 3% each and a median hold of 5 trading days. The average trade returned 4.75% (1.59% against the universe); 62% made money and 53% beat the universe. Shorts made 8.4 of its 10.1 points, mostly in AI hardware and semiconductor stocks: NBIS, COHR, ARM, CRDO, SMCI, LITE and STRL. Its largest losses were shorts in PDD and TSLA and a three-day long in SNDK.

The [full report](../../pages/research/altair-tradingagents/report.html) lists the best and worst trades, every ticker and every trade of `claude-opus-5-5`, `gpt-6-astra` and `gpt-5-5`. [Download every trade of every model (CSV)](../../pages/research/altair-tradingagents/trades.csv)

## Reproduce

```bash
python3 -m experiments.altair_tradingagents.study fetch
python3 -m experiments.altair_tradingagents.study run --end 2026-12-04
```

`fetch` reads every published decision through Altair's free public MCP endpoint (`https://altairworld.com/mcp/free`) into [`decisions.csv`](../../experiments/altair_tradingagents/decisions.csv), the frozen input of this page; skip it to rerun on that file. `run` downloads Yahoo Finance daily bars into `data/altair-tradingagents/` once, reads them from there afterwards, and writes this page's figure and files. Yahoo revises adjusted prices, so a later download can move results slightly.

## Coverage and limits

- **Short and uneven history.** Nine months of ratings, at most 21 analysis dates per model, and calls on one date move together. Models with one or two dates (`gpt-6-sol`, `gemini-4-argon`, `gemini-3-8-flash-high`) are close to a single bet. `gpt-6-2-astra`, publishing since November 21, and models with fewer than 40 directional calls are left out.
- **One market regime.** The models publishing since September did so while the covered stocks fell 14% against SPY. A model that is right in a sell-off may not be in a rally.
- **Equal weighting concentrates thin books.** A model with one or two open positions puts half or all of the book in each.
- **Same-day reruns.** When a model published twice for one ticker and date, the first decision the server lists is used. `gpt-5.5` is merged into `gpt-5-5` and `fable-5-2` into `claude-fable-5-2`.
- **No costs**, borrow fees or capacity limits.

The ratings are AI-generated research published for testing and information only; this study is not financial or investment advice.
