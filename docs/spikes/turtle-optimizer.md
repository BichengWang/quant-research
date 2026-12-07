# Can an optimizer fix the Turtle rules?

**It fixed the leverage, not the edge.** The Turtle rules were turned into eight parameters and searched with an optimizer on 2008–2018 data, maximizing the Sharpe ratio over T-bills with drawdown at most 35%. Every one of the 30 best feasible settings was the same kind of system: a slow, long-only breakout of about 55–60 days, one unit per ETF, 0.2–0.35% risk per unit and the original 2N stop. In training the winner had a Sharpe ratio of 0.56 against SPY's 0.42. On 2019–2026, which the search never scored, it fell to 0.18 and returned 4.3% a year with a 49% drawdown; SPY returned 16.1% a year with a Sharpe of 0.73. It did avoid the ruin of the original rules, which lost 35% and 43% a year over the same years.

![Growth of $1 on 2019–2026 for the winner, the next five training settings, the original systems and buy-and-hold.](../../pages/research/turtle-optimizer/holdout.png)

## The parameters

The original System 1 and System 2 from the [Turtle study](turtle.md) are points of this space and were the search's first trials, at 1% and 0.25% risk per unit.

| Parameter | Range | Original System 1 | Original System 2 |
|---|---|---:|---:|
| Entry breakout, sessions | 10–120 | 20 | 55 |
| Exit channel, as a share of the entry | 0.1–1.0 | 0.5 (10) | 0.36 (20) |
| Skip a breakout after a winning one, falling back to a breakout 2.75× as long | 0 or 1 | 1 (fallback 55) | 0 |
| Risk per unit, share of the sizing account per N | 0.1%–1% | 1% | 1% |
| Stop behind the latest fill, in N | 0.5–4 | 2 | 2 |
| Price move that adds a unit, in N | 0.25–2 | 0.5 | 0.5 |
| Units per ETF | 1–4 | 4 | 4 |
| Take short breakouts | 0 or 1 | 1 | 1 |

Everything else is the Turtle study's: 23 ETFs, total-return-adjusted prices, stop orders filled at the level or a worse open, 5 bp per side, cash earning and borrowing at the T-bill, the 6/10/12 unit limits per sector, complex and direction, and the yearly sizing account.

## How the search worked

- **Windows.** Training is January 2, 2008 to December 31, 2018. The holdout is January 2, 2019 to December 4, 2026. Every replay starts from $1 million cash on the window's first day; breakout channels and N use the history before it.
- **Objective.** Maximize the training Sharpe ratio of daily returns over the T-bill, with the training drawdown at most 35% and no account wiped out. The constraints were passed to the sampler, so it learned where the feasible region was.
- **Optimizer.** [Optuna](https://optuna.org/)'s TPE sampler, 300 trials, seed 7, about 80 seconds in total. 239 trials met the constraints.
- **After the winner was frozen.** The winner was written to disk first. It, the next five training settings, the original systems and buy-and-hold were then replayed on the holdout. The winner's Sharpe ratio was deflated for 300 trials ([Bailey and López de Prado](https://doi.org/10.3905/jpm.2014.40.5.094)), and each parameter was moved one step to see whether the result sits on a spike.

These settings were chosen before the search ran, and this is the only search run on these rules. An earlier run with the same settings and seed produced the same winner; it differed only in how settings were labelled and in replaying two neighbour moves that cannot change a one-unit system.

## What the optimizer chose

| | Winner |
|---|---|
| Entry breakout | 59 sessions |
| Exit channel | 56 sessions (share 0.94) |
| Skip after winners | No |
| Risk per unit | 0.30% |
| Stop | 2N |
| Units per ETF | 1 (no adding) |
| Shorts | No |

All 30 best feasible trials had one unit, no shorts, a 2N stop (2.25N in one), entries of 52–62 sessions and exits nearly as long as the entries. The search turned the Turtle system into a slow long-only trend filter: own an ETF after it makes a roughly three-month high, until it makes a nearly three-month low. With 0.3% risk per N on 23 ETFs, it still averaged 2.6 times its equity in gross exposure.

## Results

| Strategy | Training Sharpe | Training CAGR | Training max drawdown | Holdout Sharpe | Holdout CAGR | Holdout max drawdown | Holdout gross exposure |
|---|---:|---:|---:|---:|---:|---:|---:|
| Winner (59/56, 0.30%, long only) | 0.56 | 9.9% | 34.0% | 0.18 | 4.3% | 48.7% | 2.8× |
| Training ranks 2–6 | 0.55 | 8.7–10.7% | 28.7–34.8% | 0.19–0.25 | 4.6–5.8% | 43.0–51.0% | 2.4–3.2× |
| System 1, original, 1% risk | 0.30 | −19.0% | 98.8% | 0.18 | −35.0% | 99.7% | 17.2× |
| System 2, original, 1% risk | 0.46 | −2.6% | 99.3% | 0.09 | −43.4% | 99.8% | 14.3× |
| System 1 at 0.25% risk | 0.19 | 1.3% | 64.6% | −0.07 | −4.4% | 60.7% | 4.6× |
| System 2 at 0.25% risk | 0.40 | 8.4% | 68.8% | −0.07 | −6.2% | 69.5% | 4.2× |
| SPY held | 0.42 | 7.2% | 52.3% | 0.73 | 16.1% | 33.7% | 1.0× |
| Equal-weight basket of the 23 ETFs | 0.09 | 0.9% | 35.1% | 0.42 | 6.7% | 20.2% | 1.0× |

Year by year, total return:

| Year | Winner | SPY |
|---|---:|---:|
| 2008 | +6.2% | −36.8% |
| 2009 | +20.8% | +26.4% |
| 2010 | +30.5% | +15.1% |
| 2011 | +7.2% | +1.9% |
| 2012 | +2.8% | +16.0% |
| 2013 | +18.9% | +32.3% |
| 2014 | +20.8% | +13.5% |
| 2015 | −19.2% | +1.2% |
| 2016 | +14.4% | +12.0% |
| 2017 | +38.8% | +21.7% |
| 2018 | −16.6% | −4.6% |
| 2019 (holdout from here) | +28.3% | +31.2% |
| 2020 | +20.5% | +18.3% |
| 2021 | +10.8% | +28.7% |
| 2022 | −5.0% | −18.2% |
| 2023 | −13.3% | +26.2% |
| 2024 | −22.2% | +24.9% |
| 2025 | +37.9% | +17.7% |
| 2026, to December 4 | −7.7% | +7.6% |

- **The training edge did not carry over.** The winner beat SPY's training Sharpe by 0.13, helped by a 6% gain in 2008, when SPY fell 37%. On the holdout it trailed SPY by 0.54 and lost money in 2023 and 2024 while SPY gained more than 24% in each.
- **The deflated Sharpe test was not passed.** After allowing for 300 trials, the probability that the winner's training Sharpe beats chance was 0.42, far short of 0.95. The best of 300 settings with no skill would be expected to reach about 0.62.
- **The neighbourhood is smooth, so this is not a spike.** Moving the entry by 5 sessions or the exit share by 0.1 changed the training Sharpe by at most 0.03; the top 30 trials all sit in the same small region. That makes the choice stable, not good: the whole region decayed on the holdout.
- **The search did not find the best point near its own winner.** Turning shorts back on raised the training Sharpe to 0.60 within the constraints, and so did adding the skip rule (0.58). TPE had committed to long-only settings early: 283 of the 300 trials had shorts off. Those neighbours were not replayed on the holdout, because they were not chosen before it was seen.
- **Lower risk is what saved the account.** At 0.25–0.35% risk per unit, every top setting survived, while the original rules at 1% lost 99.7–99.8% from their holdout peaks. The original rules at 0.25% risk still lost money on the holdout, so lower risk alone did not make them profitable.

## Reproduce

From the repository root, with `optimizer/requirements.txt` installed and the Turtle study's bars frozen (`python -m experiments.turtle.study --fetch`):

```sh
python -m optimizer turtle --output-dir data/turtle-optimizer/sharpe --maximize sharpe --max-drawdown 0.35 \
  --trials 300 --seed 7
python -m unittest discover -s tests -t .
```

The output directory has `winner.json` (written before anything else is evaluated), `trials.csv`, `evaluation.csv`, `stability.csv`, `holdout.png`, `summary.json`, which records the input and code hashes, and `report.html`. `python -m optimizer report <dir> --site-root ../../../` renders the report for the site. The code is in [`optimizer/turtle.py`](../../optimizer/turtle.py), [`optimizer/turtle_report.py`](../../optimizer/turtle_report.py) and [`experiments/turtle/study.py`](../../experiments/turtle/study.py).

[Full report](../../pages/research/turtle-optimizer/sharpe/report.html) · [Every trial (CSV)](../../pages/research/turtle-optimizer/sharpe/trials.csv) · [Evaluation (CSV)](../../pages/research/turtle-optimizer/sharpe/evaluation.csv) · [Neighbour checks (CSV)](../../pages/research/turtle-optimizer/sharpe/stability.csv) · [Summary (JSON)](../../pages/research/turtle-optimizer/sharpe/summary.json)

## Coverage and limits

- **One training window, one objective, one seed.** Eleven training years contain one bear market, 2008. A Sharpe-maximizing search rewards whatever avoided it.
- **The search left part of the space unexplored.** Long-short and skip-rule settings were sampled rarely after the first trials. A longer search with several seeds would show whether a different region scores higher in training; it would still need a fresh holdout to judge.
- **Leverage is still above what most accounts can hold.** 2.4–3.2 times gross exposure needs futures or portfolio margin. Financing is charged at the T-bill rate, with no borrow fees.
- **Everything else carries over from the [Turtle study](turtle.md):** ETF proxies for futures, daily bars that cannot order a session's high and low, and survivorship of the chosen ETFs.
