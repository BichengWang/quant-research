# Can market context predict the next candle?

**Use an hourly model for the probability of a move. Keep historical sign frequencies as the directional benchmark.** In five years of walk-forward SPY tests and a reserved quarter, a binary LightGBM forecast of whether the next candle would leave its neutral band improved three-class log loss. Learning its Up/Down split gave back some of that gain. On daily liquid US equities, a simpler logistic model showed a smaller improvement that was inconclusive on the reserved 2026 dates.

## The comparison

At the completion of bar `t`, predict the open-to-close log return of the next eligible candle. Set the neutral band to half the sample standard deviation of the most recent 20 completed candle returns, including `t`. A return exactly on either boundary counts as Keep. This band describes the forecast target. Transaction costs enter a separate trading calculation.

The proposed V1 is a calibrated three-class LightGBM using own-price and market-context features. The challenger learns one probability, `q = P(|return| > band)`. Estimate `s = P(Up | move)` from completed training labels with one pseudocount on each side. Its output is `P(Down) = q(1-s)`, `P(Keep) = 1-q`, and `P(Up) = qs`. It still answers the original three-class question.

We first compared logistic regression and LightGBM on the five development years for each horizon. We also preserved each model's exact Keep probability and replaced its conditional sign forecast with the training frequency. Before scoring the final dates, we used those diagnostics to choose binary LightGBM for hourly SPY and binary logistic regression for daily stocks. Both use the full context block and the training sign frequency. The final periods were reserved within this retrospective experiment. The comparisons below keep those choices fixed.

| Sample | Forecasts / sessions | Training class frequencies | Three-class LightGBM | Selected binary model |
|---|---:|---:|---:|---:|
| Hourly SPY, 2016–2020 | 6,262 / 1,259 | 1.0697 | 1.0562 | **1.0522** |
| Hourly SPY, Jan–Mar 2021 final | 305 / 61 | 1.0589 | 1.0217 | **1.0130** |
| Daily equities, 2021–2025 | 37,650 / 1,255 | 1.0863 | 1.0836 | **1.0797** |
| Daily equities, Jan 2–Dec 2 2026 final | 6,930 / 231 | 1.0908 | 1.0938 | **1.0892** |

Entries are mean three-class log loss in natural-log units. Lower is better. All models within a row predict identical candles. The hourly and daily studies differ in universe and calendar. The [score file](../../pages/research/market-state/market-state-scores.csv) includes each model's annual log loss, multiclass Brier score, balanced accuracy, macro F1, and move and conditional-sign scores.

**Hourly.** The selected binary model beat the pooled training frequencies in all five development years. On the final quarter, its paired log-loss difference against those frequencies was −0.0459 (95% block interval −0.0708 to −0.0220). Against the three-class LightGBM it was −0.0087 (−0.0161 to −0.0004). As an additional seasonal control, quoting the training frequencies for the same clock hour scored 1.0488 in the final quarter. At 61 sessions, the estimate depends on a short span of market conditions.

**Daily.** The selected binary logistic model beat training frequencies in four of five development years and lagged in 2022. Its final improvement was −0.0016 (−0.0078 to +0.0040). Against the direct three-class logistic model it improved by −0.0061 (−0.0108 to −0.0017). A binary LightGBM scored 1.0879 on these same final dates. Choosing that model now would require another evaluation period.

## What the models learned

- **Direction.** Score the sign only on realized moves. During development, full LightGBM's conditional sign log loss was 0.6925 hourly and 0.6954 daily. Quoting the training sign rate scored 0.6895 and 0.6929. That ordering persisted in the final samples (hourly 0.7012 vs 0.6928, daily 0.6967 vs 0.6938). Daily LightGBM still guessed the more likely sign correctly on 51.9% of final moves, versus 49.3% for the fixed sign. Its poorer probability score is why hit rate alone would have given a different verdict. The same-slot 60-observation hourly control scored well on final sign loss (0.6712) after lagging the fixed sign in development (0.7009 vs 0.6895). It warrants a fresh replication if sign is the objective.
- **Time of day and peers.** On hourly development data, the three-class LightGBM with own features scored 1.0605. Adding the target clock hour improved it to 1.0560. Adding previous-session features took it to 1.0552 and adding AAPL, BAC and IBM took it to 1.0562. The three peers helped in the final quarter relative to the preceding model, but gave no consistent incremental gain. Clock hour is the first context feature to include.
- **Market sensitivity.** On daily development data, logistic regression scored 1.0802 with own features, 1.0792 after adding SPY, and 1.0787 after including 60-session market beta, beta times the observed market return, and the residual. On the final dates, own features alone scored 1.0935 and the full model scored 1.0953. This is weak support for making beta central to a directional model. No signed order flow, order-book depth, vintage fundamentals or timestamped news enter this experiment.
- **Calibration.** The daily model gave 943 final forecasts a mean Keep probability of 53.7%. Only 45.3% stayed inside the band. The hourly 40–50% bin was close to calibrated (44.6% forecast, 44.7% observed, 94 bars). Treat higher-confidence hourly bins cautiously given their sample sizes.

![Observed versus forecast probability of Keep on the two final samples, with counts for each bin.](../../pages/research/market-state/market-state-calibration.png)

**Trading check.** A long/cash illustration enters only when the expected candle return exceeds the assumed round-trip cost. It estimates mean simple returns in each class in units of the decision-time band, using training data only, and weights them by the forecast probabilities. Each daily name has one of 30 equal capital slots. SPY gets one sequential slot. Each position closes at the end of its bar. At 5 bp per round trip, the selected hourly model made zero trades in both samples. The selected daily model made 315 entries in the final period for a cumulative **−0.09%**, with a 6.94% maximum drawdown measured at session closes. At 10 bp it took no trades. The hourly illustration assumes immediate execution at the bar boundary. Actual spreads, latency, market impact, fractional-position implementation and cash yield are outside this calculation.

## Inputs and validation

| | Hourly | Daily |
|---|---|---|
| Target universe | SPY, with AAPL, BAC and IBM as three observable peers | Each year select the 30 members with the highest median dollar volume across all 60 preceding SPY sessions. Use the last available roster at formation and check membership again at the decision close. |
| Forecast time | At an exact New York clock boundary using the hour just completed. Predict the following full hour within the same regular session. Normal target starts are 11:00 through 15:00 ET. | At the preceding SPY session's close. Tomorrow's open enters only the realized label. |
| Market inputs | Returns, range, location in the bar, relative volume for that clock hour, range per unit of relative volume, session return, volume-weighted typical-price approximation, clock hour, completed daily state, and three peers' returns and breadth. | Candle, total-return-adjusted close changes, implied adjusted overnight return, range, relative dollar volume, corresponding SPY features, rolling beta and residual. The candle uses same-session open and close on a common price basis. |
| Coverage | Exchange calendar and early closes from the same pinned release. The 09:30–10:00 stub contributes to session aggregates. Only complete observed hours can become targets. Two development-input rows in 2013 lack a peer observation. | Reindex to observed SPY sessions. Remove published no-trade rows, reject invalid observations, require complete rolling histories, and keep unreplaced vacancies in cash. All 6,930 final slots had usable labels. Historical constituents and prices come from a later, revised release. Original publication-time vintages remain unverified. |

The pinned hourly sample contains raw OHLCV and exchange hours. Daily membership is reconstructed from historical roster changes, including names that later left the universe. Sampling the largest 30 names limits generalization. The daily source is a rolling release. The archived bytes below identify the run. [LEAN sample data](https://github.com/QuantConnect/Lean/tree/5871a1d2832b2e604d65060abce3ecd5d9a14c6a/Data) · [Daily price and membership release](https://github.com/Johnbrick123/sp500-data/releases/tag/data)

- Train on every available year before the calibration year. Fit a single temperature on the calendar year immediately preceding the test year and score the following year once. Purge the last observed session from each training and calibration period. Split all names and hourly slots together by target session. The first labeled input years are 2010 hourly and 2015 daily.
- Model settings are fixed. Logistic regression standardizes using the training distribution. LightGBM uses 100 trees, seven leaves, learning rate 0.04, minimum leaf size 100 and L2 penalty 5. The empirical baseline applies the current neutral band to 60 earlier candles of the same security, matching the target clock hour for SPY. No feature uses the next candle's opening gap.
- Loss intervals resample paired **20-session blocks** within test years, with all names and bars from a sampled session kept together. The estimator weights observations as in the headline loss. These are descriptive 95% intervals from 2,000 circular-block draws, without adjustment for the exploratory comparisons. The 61-session hourly final has only about three nonoverlapping blocks.
- The proposed research mechanisms remain hypotheses. Cont, Kukanov and Stoikov measured contemporaneous price impact using order-book events. Aleti, Bollerslev and Siggaard forecast 15-minute aggregate market returns from lagged factor returns. The November 2026 architecture study optimized volatility-targeted portfolio Sharpe on daily futures. None tested this equity candle classifier. [Order-book impact](https://arxiv.org/abs/1011.6402) · [Intraday factor returns](https://doi.org/10.1287/mnsc.2023.01657) · [Futures architecture benchmark](https://doi.org/10.1002/for.70233)

**Next experiment.** Keep the selected move forecast fixed. On fresh sessions, change only the conditional sign model. Test a timestamped order-flow imbalance × spread/depth feature for hourly bars or a point-in-time earnings-surprise feature for daily bars. Score the added information on conditional sign log loss and net returns at observable fills. Those two checks would justify spending time on a shared recurrent state.

## Reproduce the spike

The research dependencies are isolated from the standard-library TD9 engine. These commands use Python 3.13. On macOS, LightGBM also needs the OpenMP runtime.

```sh
uv venv --python 3.13 .venv
uv pip install --python .venv/bin/python -r experiments/market_state/requirements.txt
source .venv/bin/activate

# Point this at the archived directory containing the three daily source files.
daily_source=data/sp500-source
run_dir=data/market-state

python -m experiments.market_state.daily --source "$daily_source" --last-year 2026 \
  --output "$run_dir/daily-final.parquet"
python -m experiments.market_state.hourly --fetch --last-year 2021 \
  --output "$run_dir/hourly-final.parquet"

python -m experiments.market_state.evaluate "$run_dir/hourly-final.parquet" \
  --first-test 2016 --last-test 2020 --slots 1 --output "$run_dir/hourly-fit"
python -m experiments.market_state.evaluate "$run_dir/hourly-final.parquet" \
  --first-test 2021 --last-test 2021 --slots 1 --output "$run_dir/hourly-final-fit"
python -m experiments.market_state.evaluate "$run_dir/daily-final.parquet" \
  --first-test 2021 --last-test 2025 --slots 30 --output "$run_dir/daily-fit"
python -m experiments.market_state.evaluate "$run_dir/daily-final.parquet" \
  --first-test 2026 --last-test 2026 --slots 30 --output "$run_dir/daily-final-fit"
python -m experiments.market_state.report
python -m unittest discover -s experiments/market_state
```

Each fit writes per-candle forecasts, annual and pooled scores, paired intervals, class reliability bins and trading results at 0, 5 and 10 bp into the local output directory. The hourly loader checks every downloaded file against its pinned hash and runs offline when cached. The daily builder records source hashes, annual cohorts and coverage in a JSON file alongside the panel. Exact replay uses these archived inputs.

| Daily input | SHA-256 |
|---|---|
| prices.parquet | `602c1c4721de3362a2fac1f7b44f0ad7b9efd813d116f30eb438e4609b469bdc` |
| members.parquet | `dafd6ff72924270536978ebbfce32e91f1ece15e952093ed774783d622539ecc` |
| no_trade_days.csv | `e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1` |
