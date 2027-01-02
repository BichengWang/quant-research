# Which AI portfolio on Autopilot did best?

**GPT, narrowly and not provably.** Four portfolios on the Autopilot copy-trading app are picked by GPT, Claude, Grok and DeepSeek and run by the same provider, Dr. Lira's AI Finance Labs. From March 3, 2026, when all four were live, to December 31, GPT returned 21.5% after fees with the smallest drawdown, against 7.5% for SPY. No gap between two of the models is statistically significant, and none has a significant edge over SPY.

![Returns from March 3 to December 31, 2026: GPT 21.5%, Grok 18.8%, Claude 18.6%, SPY 7.5% and DeepSeek 5.8%.](../../pages/research/autopilot-portfolios/since-march-2026.svg)

## The four models on the same dates

March 3 to December 31, 2026. Portfolio returns are after subscription fees on a $50,000 account. [Download both windows (CSV)](../../pages/research/autopilot-portfolios/four-models.csv)

| Portfolio | Return | Max drawdown | Volatility | Sharpe | Beta |
|---|---:|---:|---:|---:|---:|
| GPT | 21.5% | 9.8% | 22% | 0.99 | 0.83 |
| Grok | 18.8% | 19.3% | 34% | 0.67 | 1.40 |
| Claude | 18.6% | 16.3% | 23% | 0.86 | 0.91 |
| DeepSeek | 5.8% | 25.1% | 32% | 0.26 | 1.36 |
| SPY | 7.5% | 11.6% | 17% | 0.38 | 1.00 |
| QQQ | 10.7% | 19.9% | 26% | 0.46 | 1.46 |

- **GPT was the steadiest.** It also has the longest record, since May 2023. Since then it has returned 106%, against 84% for SPY and 107% for QQQ.
- **Grok took more risk for a similar result.** Its volatility was about 1.5 times GPT's.
- **Claude overlaps least with the others.** Its daily correlation with GPT was 0.57, against 0.79 for Grok and 0.83 for DeepSeek. Its record is only ten months long.
- **DeepSeek faded.** It gained 36% in the first half of 2026 and lost 6% in the second.

## A longer window without Claude

Claude had not launched on February 11, 2025. Over the longer window Grok and DeepSeek returned more than GPT, with deeper drawdowns.

![Returns from February 11, 2025 to December 31, 2026: Grok 64.1%, DeepSeek 63.3%, GPT 55.1% and SPY 22.3%.](../../pages/research/autopilot-portfolios/since-february-2025.svg)

| Portfolio | Return | Max drawdown | Volatility | Sharpe | Beta |
|---|---:|---:|---:|---:|---:|
| Grok | 64.1% | 19.3% | 28% | 0.95 | 1.11 |
| DeepSeek | 63.3% | 25.1% | 26% | 0.98 | 1.06 |
| GPT | 55.1% | 13.2% | 19% | 1.12 | 0.77 |
| SPY | 22.3% | 18.8% | 18% | 0.47 | 1.00 |
| QQQ | 26.8% | 22.8% | 24% | 0.48 | 1.28 |

## The setup can matter more than the model

Another provider, Rallies, runs the same model families its own way. Returns from April 1 to December 31, 2026:

| Model | Dr. Lira | Rallies |
|---|---:|---:|
| GPT | 25% | 96% |
| Claude | 16% | 16% |
| Grok | 19% | 11% |

Rallies' ChatGPT had the highest return of all 132 portfolios live over those dates. It made 95% by June 30 and 0.8% in the six months after. Taken alone its alpha on SPY looks significant (t = 2.1), but a bootstrap that accounts for picking the best of 132 gives a lead this strong 22% of the time by luck.

## Other portfolios

Each portfolio from its own start to December 31, 2026, with SPY on the same dates. [Download every portfolio with more than 60 sessions (CSV)](../../pages/research/autopilot-portfolios/since-start.csv)

| Portfolio | Picked by AI | Start | Return | SPY | 2026 | Max drawdown | Sharpe |
|---|---|---|---:|---:|---:|---:|---:|
| AI World War III | Yes | Oct 2023 | 214% | 80% | 8.5% | 23% | 1.29 |
| Inverse Cramer | No | Jan 2023 | 213% | 88% | 35.0% | 27% | 1.08 |
| Pelosi Tracker+ | No | Jan 2023 | 193% | 100% | 9.4% | 32% | 0.92 |
| Actively Managed | No | Jan 2025 | 113% | 23% | 29.3% | 29% | 1.12 |
| ChatGPT (Rallies) | Yes | Apr 2026 | 96% | 11% | — | 13% | 3.05 |
| Wolff's Flagship | No | Dec 2024 | 94% | 23% | 5.5% | 48% | 0.89 |
| Perplexity Finance | Yes | Oct 2025 | 35% | 9% | 19.9% | 17% | 0.97 |
| AI ❤️ BTC | Yes | Oct 2025 | −60% | 9% | −40.9% | 64% | −0.77 |

- **AI World War III is a defense-stock theme.** SHLD, a defense fund, returned 162% over the same dates.
- **Inverse Cramer led 2026.** It buys stocks Jim Cramer is bearish on, and had the highest return and Sharpe ratio of the portfolios with a full year. Its alpha on SPY was still not significant (t = 1.4).

## Most portfolios trailed the index

Of the 101 portfolios with a full 2026, 31 beat SPY's 7.3%. Five of the seven picked by AI did. None had an alpha on SPY with a t-statistic above 1.4. [Download 2026 (CSV)](../../pages/research/autopilot-portfolios/year-2026.csv)

Buying the previous year's winners did not help. Of the 34 portfolios with both years, the top six of 2025 averaged 4.0% in 2026 and the rest 3.5%.

An independent [NBER working paper](https://www.nber.org/papers/w35153) followed about eight months of live stock picks by chatbots. By [one summary](https://www.scienceofmoney.org/when-chatbots-play-stock-picker-what-ai-actually-recommends-for-your-portfolio-559/), they leaned on large technology stocks and momentum, with no reliable extra return after adjusting for that.

## Method and limits

- **Returns.** The daily series behind the charts on Autopilot's public portfolio pages, saved on January 1, 2027 for all 215 listed portfolios. Autopilot describes them as aggregated results of client accounts, after fees on an assumed $50,000. They have not been independently audited. Dr. Lira's plan costs $169.95 a year, which is 0.34% of $50,000 but 3.4% of $5,000.
- **Autopilot's figures sometimes conflict.** For December 28, 2026 its [listing](https://start.joinautopilot.com/strategies) gives Pelosi Tracker+ a 264% return since its start and its chart 197%. The pairs are 114% and 69% for Citadel Tracker, 75% and 67% for Grok, and 66% and 73% for DeepSeek. This study uses the chart series throughout.
- **Survivorship.** Portfolios that Autopilot no longer lists are missing, so the group probably looks better than it was.
- **Statistics.** SPY and QQQ include dividends, and T-bills are the BIL fund. Alpha t-statistics are Newey–West with five lags. The best-of-132 test resamples ten-session blocks 2,000 times after removing each portfolio's alpha. Taxes are excluded.
- **After the fact.** No protocol was registered before the results were seen, so this describes what happened and does not forecast.

This is research for information only, not investment advice.

## Reproduce

Autopilot rejects scripted requests for its portfolio pages, so the inputs have to be saved from a browser. [`study.py`](../../experiments/autopilot_portfolios/study.py) lists the files it expects. The repository does not redistribute the raw series. The test results are in [`summary.json`](../../pages/research/autopilot-portfolios/summary.json).

```sh
uv run --no-project --python 3.13 --with-requirements experiments/autopilot_portfolios/requirements.txt \
  python -m experiments.autopilot_portfolios.study <input-dir> --output pages/research/autopilot-portfolios
```
