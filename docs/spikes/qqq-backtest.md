# Do the candle models transfer to QQQ?

**The hourly forecast recognized some quiet bars on QQQ. Neither horizon produced a positive full-period trading return at a five-basis-point round-trip cost.** The previously selected hourly model stayed in cash. The selected daily model made one trade. The original three-class LightGBM traded more often and its modest gross gains disappeared after costs on both horizons.

## Funded replay

Each account starts with $100,000. Returns are cumulative after costs. Drawdown uses session-closing equity including idle cash. An entry is one completed round trip. The passive account holds overnight and collects cash dividends.

| Test period | Policy | Entries | Return | Max drawdown | Daily Sharpe |
|---|---|---:|---:|---:|---:|
| Hourly, Jan 2018–Mar 2021 | Selected binary LightGBM | 0 | 0.00% | 0.00% | — |
| | Three-class LightGBM | 83 | −1.95% | 6.31% | −0.17 |
| | Enter every scored candle | 2,171 | −72.38% | 72.64% | −3.40 |
| | Continuous buy-and-hold | 1 | +106.66% | 28.19% | 1.00 |
| Daily, Jan 2021–Dec 2 2026 | Selected binary logistic | 1 | −1.67% | 1.67% | — |
| | Three-class LightGBM | 261 | −7.43% | 21.35% | −0.07 |
| | Enter every scored candle | 1,486 | −42.26% | 46.14% | −0.41 |
| | Continuous buy-and-hold | 1 | +115.77% | 34.91% | 0.69 |

The selected daily model bought 220 shares on April 10, 2025 at $453.56 and sold at $446.18, paying $49.49 in total fees. Its estimated return before entry was 5.33 bp, just above the 5 bp hurdle. A Sharpe ratio estimated from that one position is uninformative. For the three-class model, raising round-trip costs from 0 to 5 to 10 bp changed the hourly return from +2.20% to −1.95% to −5.94%, and the daily return from +5.40% to −7.43% to −18.78%. All three runs use the same entry signals.

![Session-closing value of the two candidate models and continuous QQQ ownership at the five-basis-point cost.](../../pages/research/qqq-backtest/qqq-equity.png)

With fresh capital for **January–March 2021** hourly, the selected model made zero trades, the direct model made eight and returned +0.17%, and QQQ ownership returned +1.35%. For **January–December 2, 2026** daily, the selected model stayed in cash, the direct model made 54 trades and returned −12.15%, and ownership returned +7.76%. Buy-and-hold uses the full daily price and cash-distribution tape across each replay window. The always-enter comparison isolates exposure to the same eligible candles. [Returns, fees, exposure and risk metrics at each cost](../../pages/research/qqq-backtest/qqq-performance.csv)

## Forecast performance

Applying the earlier study's features, neutral band, model choices and annual training procedure keeps this a test of transfer. All hourly fitting and calibration used SPY. All daily fitting and calibration used the original annual 30-stock cohorts. QQQ supplied only the decision-time inputs, historical-candle baseline and realized outcomes. The sign of a move in the selected model comes from the source training frequency.

| Horizon | Scored candles | Baseline log loss¹ | Selected log loss | Direct log loss | Selected three-class accuracy | Direct three-class accuracy |
|---|---:|---:|---:|---:|---:|---:|
| Hourly | 2,171 | 1.0705 | 1.0552 | 1.0532 | 44.4% | 45.7% |
| Daily | 1,486 | 1.0906 | 1.0848 | 1.0871 | 39.7% | 40.2% |

¹ Baseline probabilities are the source training class frequencies. Lower log loss is better. The paired selected-minus-baseline difference was −0.0153 hourly (95% block interval −0.0214 to −0.0082) and −0.0057 daily (−0.0136 to +0.0016). Resampling keeps observations from the same scored session together in 20-session blocks within each year. The selected hourly result also beat training frequencies conditioned on the target clock hour (1.0701). On the small final hourly sample of 135 forecasts, the selected model scored 1.0661 versus 1.0609 for the pooled baseline. On the 231 final daily forecasts it scored 1.0977 versus 1.0931. [Forecast scores by year and model](../../pages/research/qqq-backtest/qqq-forecast-scores.csv)

## Data and execution

- **Daily.** The archived equity release contained every one of the 1,486 QQQ sessions. The target is next-session log(close/open). The panel retains actual OHLCV and explicit ex-date cash distributions for execution. QQQ had 24 distributions and zero splits in this window. The passive ledger buys whole shares once, holds dividends as cash and liquidates at the final close. Open, close and dividend matched a second archived Yahoo export on all 3,061 common sessions. The original daily data hashes and model settings are in the [candle study](market-state.md).
- **Hourly.** Aggregate the pinned QQQ minute archive into New York regular-session bars. The short opening slot begins at 09:30. Require trades in the first and last minute of each execution bar. Use the existing LEAN calendar and AAPL/BAC/IBM context through March 31, 2021. Sessions with missing opening observations can invalidate both current and trailing features. There were 5,551 usable execution bars over 817 sessions, including a complete opening slot on 748 sessions. The model scored **2,171 of 4,061 scheduled forecast hours (53.5%)**, spread over 483 sessions. Its final quarter covered 135 of 305 hours. The replay holds cash outside scored opportunities. Performance for excluded hours is unknown. The minute archive leaves its upstream venue unspecified. Among matched session-opening and closing bars, median absolute price differences from the daily feed were 1.90 and 1.88 bp. Continuous ownership on both horizons uses the independent daily open/close series. [QQQ minute archive](https://github.com/alb3rtl/ORB-analysis/tree/6ebb17fb4c67bca5ea419018ad89b5390e63c4cd) · [LEAN source and calendar](https://github.com/QuantConnect/Lean/tree/5871a1d2832b2e604d65060abce3ecd5d9a14c6a/Data)
- **Fill mechanics.** Backtrader 1.9.78.123 runs the orders locally. Each real candle supplies two price events, its observed open and close. The signal is fixed before entry. At the opening print, the broker sizes the largest affordable whole-share position after fees. Immediately after entry, the strategy queues the exit for the close. The hourly rule assumes zero processing latency at the boundary. The simulation charges half the stated cost on each leg, pays no interest on cash and models no further spread or market impact. An independent scalar ledger checks every order quantity, price, commission, cash distribution and closing equity mark. [Backtrader](https://github.com/mementum/backtrader) · [Opening-price sizing](https://www.backtrader.com/docu/cerebro/cheat-on-open/cheat-on-open/)

## Reproduce

Use the study's Python 3.13 environment with the updated requirements. The original SPY and stock training panels must be present from the [study replay](market-state.md#reproduce-the-spike). The inputs, forecasts, trade ledgers and equity series are local files.

```sh
uv pip install --python .venv/bin/python -r experiments/market_state/requirements.txt
source .venv/bin/activate
run_dir=data/market-state
daily_source=data/sp500-source

python -m experiments.market_state.qqq_daily --source "$daily_source"
python -m experiments.market_state.hourly --symbol QQQ --fetch --last-year 2021 \
  --bars-output "$run_dir/qqq-hourly-bars.parquet"
python -m experiments.market_state.qqq_transfer --source "$run_dir/daily-final.parquet" \
  --target "$run_dir/qqq-daily.parquet" --daily-bars "$run_dir/qqq-bars.csv" \
  --first-year 2021 --end 2026-12-02 --output "$run_dir/qqq-daily-fit"
python -m experiments.market_state.qqq_transfer --source "$run_dir/hourly-final.parquet" \
  --target "$run_dir/qqq-hourly.parquet" --daily-bars "$run_dir/qqq-bars.csv" \
  --hourly-bars "$run_dir/qqq-hourly-bars.parquet" --first-year 2018 --end 2021-03-31 \
  --output "$run_dir/qqq-hourly-fit"

for horizon in daily hourly; do
  fit="$run_dir/qqq-$horizon-fit"
  if [ "$horizon" = hourly ]; then year=2021; else year=2026; fi
  for model in selected direct; do
    input=events.parquet
    if [ "$model" = direct ]; then input=events-direct.parquet; fi
    python -m experiments.market_state.qqq_backtest "$fit/$input" \
      --passive-daily "$run_dir/qqq-daily.parquet" --output "$fit/$model"
    python -m experiments.market_state.qqq_backtest "$fit/$input" --year "$year" \
      --passive-daily "$run_dir/qqq-daily.parquet" --output "$fit/$model-final"
  done
done
python -m experiments.market_state.qqq_report
python -m unittest discover -s experiments/market_state
```
