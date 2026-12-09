# TD9 across tickers: frozen protocol

**Question.** Is there a TD9 rule that is stable on 1995–2014 data and then beats its benchmark on 2015–2026 data it never saw? The search runs on two universes: 26 ETFs across asset classes, and S&P 500 stocks as they were in the index on each date (delisted names included). A second question: does the TD9 rule that worked best on a ticker before 2015 keep working on that ticker afterwards? Every rule, parameter, gate and cost below was fixed before any return was computed.

## Decisions fixed before measuring outcomes

- **Inputs.** Yahoo Finance daily bars (open, high, low, close, adjusted close) from January 1993 through December 4, 2026 for 26 ETFs and the 13-week T-bill (^IRX), frozen to local CSVs with SHA-256 hashes in the manifest:
  - US equity: SPY, QQQ, IWM, DIA, MDY
  - Sectors: XLB, XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY
  - International and real estate: EFA, EEM, EWJ, VNQ
  - Bonds: TLT, IEF, LQD, HYG
  - Commodities: GLD, SLV, DBC, USO
  
  Stocks come from the frozen S&P 500 archive with historical membership used by the [weekly ranking study](spikes/weekly-indicators.md) (same SHA-256 hashes), through December 2, 2026. Many delisted stocks in it have no opening, high or low prices before 2005, so stock rules use adjusted closes only.
- **Samples.** Development is January 3, 1995 through December 31, 2014; its halves split at January 1, 2005. Holdout is January 2, 2015 through the last session. The development stage cuts every price series at December 31, 2014 before computing anything; the holdout stage runs only on the rules the development stage froze to disk.
- **TD9 setup.** A buy setup is 9 consecutive bar closes below the close 4 bars earlier; a sell setup is 9 consecutive closes above it. An equal close breaks the streak; a streak longer than 9 signals once. Bars are sessions (daily) or calendar weeks (weekly; the week's last close). Neighbouring setups for the robustness gate use lag 3 or 5 and count 8 or 10.
- **Rule grid.** Every rule is long only:
  - Bars: daily or weekly.
  - Signal: buy setup (buy the dip) or sell setup (buy the rally).
  - Trend at the signal bar: any; up (close above its 200-session average, or 40-week average on weekly bars); down (at or below it). A security needs 200 observed sessions (40 weeks) before it can signal, under every filter.
  - Perfection, ETFs only (stocks lack highs and lows): any; or perfected, where the lower low of bars 8 and 9 is at or below the lower low of bars 6 and 7 (buy), or the higher high of bars 8 and 9 is at or above the higher high of bars 6 and 7 (sell). Weekly highs and lows are the week's extremes of the adjusted series.
  - Hold: 3, 5, 9, 13 or 21 sessions on daily bars; 2, 4, 9 or 13 weeks on weekly bars.
  
  That is 108 ETF rules and 54 stock rules.
- **Execution.** The signal uses the close of the bar's last session. The position is bought at the close of the next session and sold at the close H bars later: H sessions after entry on daily bars, the first session of the week H weeks after the entry week on weekly bars. A new signal during a trade extends it. Returns are close-to-close on adjusted closes, so dividends are included. Stocks must be index members on the signal date; once bought they are held to the exit even if removed. A stock with no close on a session earns its return at its next observed close; after its last close it earns nothing.
- **Pooled book.** Each rule runs as one shared-capital book per universe. On every session each open trade gets 1 ÷ max(K, open trades) of capital, with K = 5 for ETFs and K = 20 for stocks. The rest earns the T-bill. Costs are charged per side on every change in target weight: 2 bp for ETFs, 5 bp for stocks. Weight drift between sessions is not traded.
- **Benchmarks.** ETFs: an equal-weight book of every ETF with a return that session. Stocks: an equal-weight book of the index members as of the previous close. Both rebalance daily at no cost. SPY is reported beside them.
- **Statistics.** Returns are measured over the T-bill (^IRX ÷ 252 per session). Sharpe is mean ÷ standard deviation × √252 over every session of the sample. Alpha and beta come from an ordinary least-squares fit of the rule's daily excess return on its benchmark's; alpha is annualized × 252. Its 95% interval comes from 2,000 circular block-bootstrap draws of 21-session blocks, seed 41, refitting both coefficients in each draw. An instrument's edge is its mean daily excess return on sessions it is held, minus its mean on every eligible session (sessions with a price, and for stocks only while a member), counted for instruments with at least 5 signals in the sample.
- **Development gates.** A rule is stable if on development data:
  1. its alpha's 95% interval is above zero;
  2. its alpha is positive in both halves;
  3. at least 60% of instruments have a positive edge;
  4. its Sharpe is above its benchmark's;
  5. all four neighbouring setups (lag 3 or 5, count 8 or 10, everything else unchanged) have positive alpha.
- **Freezing.** Stable rules are ranked by development Sharpe, and the top 3 per universe are frozen to `frozen.json` with their development statistics. Four reference arms are frozen beside them whatever their gates: the plain TD9 buy setup held 9 bars, with no trend or perfection filter, on daily and weekly bars, in each universe. If no rule is stable in a universe, only its reference arms go to the holdout.
- **Holdout gates.** A frozen rule is a stable outperformer only if on holdout data:
  1. its Sharpe is above its benchmark's;
  2. its alpha's 95% interval is above zero;
  3. its alpha is positive in at least 8 of the 12 calendar years 2015–2026, using the full-holdout beta;
  4. its alpha stays positive when every entry and exit is one session late;
  5. its alpha stays positive at twice the costs.
- **Descriptive, not gates.** The deflated Sharpe ratio ([Bailey and López de Prado 2014](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2460551)) of each frozen rule's holdout Sharpe, with the universe's grid size as trials and the variance of development Sharpes across the grid. Per-ticker persistence: for every frozen rule and reference arm, the Spearman correlation between each instrument's development and holdout edge, and the holdout edge of the third of instruments with the best development edge against the worst third. For ETFs, the same rules entered at the next session's open. A version scaled to the benchmark's development volatility (leverage fixed on development data, at most 3×, borrowing at the T-bill plus 1%), to compare compound growth.

## Amendment after the development stage

Written on December 8, 2026, after the development results and before any holdout return was computed. No rule in either universe passed all five development gates, and none passed more than three, so the holdout would have tested only the reference arms. To also test the most promising TD9 rule, the holdout adds one **near-miss** arm per universe: the rule that passed the most development gates, ties broken by development alpha. It faces the same holdout gates. The development stage was rerun with this one change to write the arms into `frozen.json`; its grid of 162 rules came out byte-identical.

## Follow-up on pre-1995 data

Written on December 9, 2026, after the holdout and before any pre-1995 return was computed. The holdout used up the 2015–2026 data. The scan's only lead was the plain weekly buy setup: on stocks it was followed by positive 9-week excess returns in both periods, and on ETFs it had a positive edge in both periods on 10 of 14 US equity ETFs. No TD9 study in this repository has used data before 1993 (the index) or 1995 (stocks), so that data serves as a second, earlier holdout for this one rule. Nothing else from the grid is tested.

- **Inputs.** The S&P 500 price index (^GSPC, no dividends) from Yahoo, December 30, 1927 through December 31, 1992, the month before SPY listed, frozen with its SHA-256 hash; ^IRX from its first day. Stocks: the same archive's adjusted closes from January 1968 and its point-in-time members from the first roster (January 2, 1970) through December 31, 1994, on the ^GSPC session calendar.
- **Rule.** Unchanged from the scan: the weekly TD9 buy setup (lag 4, count 9) after 40 weeks of history, bought at the next session's close and sold at the close of the first session 9 weeks after the entry week.
- **Tests.**
  1. *Index signal.* Each setup's 9-week price return minus the mean 9-week return of an entry in every week of the sample. Passes if the mean is positive and fewer than 5% of 10,000 random sets of the same number of weekly entries (seed 41) have a mean at least as high.
  2. *Index overlay, 1960–1992* (when the T-bill series exists). Hold the index at 1× and at 2× for the 9 weeks after each setup, borrowing at the T-bill and paying 2 bp per side on each change. Passes if its alpha against the 1× hold has a 95% interval above zero (the scan's bootstrap) and its Sharpe is above the 1× hold's.
  3. *Stock signal.* Each setup on an index member: the stock's 9-week return minus the equal-weight member benchmark's over the same sessions. Passes if the mean is positive with a 95% interval above zero, from 2,000 resamples of signal weeks (seed 41).
  4. *Stock book.* The scan's pooled book (K = 20, 5 bp a side) over 1970–1994. Passes if its alpha interval is above zero and its Sharpe is above the equal-weight benchmark's.
- **Verdict.** The weekly buy setup has an edge if tests 1 and 3 pass. It is a strategy worth trading only if test 2 or test 4 also passes.

## Execution and proof

1. `experiments/td9_scan/study.py` and `test_study.py`. Tests cover setup counting against the engine's TD9 counter, future-price invariance of signals and filters, the development stage never reading a price after 2014, trade extension and weekly exits across holidays, pooled weights and costs, and the bootstrap.
2. `python -m experiments.td9_scan.study development` writes the grid and `frozen.json`; `python -m experiments.td9_scan.study holdout` refuses to run without it. Each runs once. The result is published whether or not any rule passes, without retuning.
