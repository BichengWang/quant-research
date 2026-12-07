# Turtle rules on ETFs: frozen protocol

**Question.** Do the original Turtle trading rules, run as written, make money on a diversified set of US-listed ETFs from 2008 through 2026, after costs and over the T-bill? Do they beat holding SPY or an equal-weight basket of the same ETFs? Every rule, parameter, cost and comparison below was fixed before any return was computed. Nothing is tuned.

The rules follow Curtis Faith, *The Original Turtle Trading Rules* (2003), and *Way of the Turtle* (2007).

## Decisions fixed before measuring outcomes

- **Inputs.** Yahoo Finance daily bars (open, high, low, close, adjusted close) for the 23 ETFs below, plus SPY's session calendar and ^IRX for the T-bill, through December 4, 2026. Frozen to local CSVs with SHA-256 hashes in the summary. Open, high and low are scaled by adjusted close ÷ close, so every price is total-return adjusted: longs earn distributions and shorts pay them, with no separate dividend cash flow.
- **Universe and groups.** The Turtles traded futures; these ETFs stand in for the same sectors. A sector is the rules' "closely correlated" group and a complex their "loosely correlated" group.

  | Complex | Sector | ETFs |
  |---|---|---|
  | Equities | US equity | SPY, QQQ, IWM |
  | Equities | International equity | EFA, EEM, EWJ |
  | Equities | Real estate | VNQ |
  | Rates | Treasuries | TLT, IEF |
  | Rates | Credit | LQD, HYG |
  | Metals | Precious metals | GLD, SLV |
  | Energy | Energy | USO, UNG, DBC |
  | Agriculture | Agriculture | DBA |
  | Currencies | European currencies | FXE, FXB, FXF |
  | Currencies | Commodity currencies | FXA, FXC |
  | Currencies | Yen | FXY |

- **Sample.** Each run starts from $1,000,000 cash on January 2, 2008, the first year every ETF has at least 56 sessions of history, and ends on the last session. Indicators use history before the start. 2015–2026 is reported as a subperiod, to compare with the 12-month trend rule in [the Sharpe scan](spikes/sharpe-scan.md).
- **Volatility (N).** True range uses adjusted prices. N is Wilder's 20-day average: seeded with the mean of the first 20 true ranges, then N = (19 × previous N + true range) ÷ 20. Decisions on day *t* use N through day *t − 1*.
- **Unit size.** One unit risks 1% of the sizing account per N: shares = 0.01 × account ÷ N, fractional shares allowed. The sizing account is the equity on the year's first session; each 10% drop in equity below that level cuts it by 20% (down 10% trades as 80%, down 20% as 64%). Gains within the year do not raise it. Every unit in a position has the first unit's share count.
- **System 1.** Enter when price exceeds the high (long) or low (short) of the prior 20 sessions. Skip the entry if the previous 20-session breakout in that market, taken or not, would have been a winner; then enter instead on a 55-session breakout. Exit at the 10-session opposite channel. A breakout counts as a winner if, ignoring added units, it would have exited at the 10-session channel above its entry price (below, for a short); a 2N stop or an unprofitable exit makes it a loser.
- **System 2.** Enter on every 55-session breakout and exit at the 20-session opposite channel.
- **Adding units and stops.** Add one unit each time price moves ½N (the N at the first entry) beyond the previous fill, up to 4 units. Every unit's stop is 2N below the latest fill for longs (above it for shorts).
- **Limits.** At most 4 units per ETF, and in any one direction 6 per sector, 10 per complex and 12 across the portfolio. A unit that would break a limit is not traded. ETFs are processed in the table's order within a session.
- **Execution (primary).** Entries, adds, stops and exits are stop orders that fill at the trigger level, or at the open when the session gaps through it. Exit levels are checked before entries and adds. When an ETF triggers both a long and a short entry in one session, the side whose level is nearer the open fills. A unit added or entered in a session whose low (high, for shorts) reaches the new stop is assumed stopped out at the stop that session.
- **Execution (robustness).** Every trigger is checked on the close instead, against levels from the sessions before that close, and fills at the next open.
- **Accounting.** Cash, including short sale proceeds, earns the T-bill (^IRX ÷ 252 per session) and borrowed cash pays it, so a position earns its excess return over the T-bill, as a futures position would. There are no margin limits, borrow fees or leverage caps; gross exposure is reported. Costs are 5 bp of traded value per side. 0 bp and 10 bp are reported as robustness cases.
- **Candidates.** `system1`, `system2`, and `combined`: two separate accounts with half the capital each, one per system, never rebalanced.
- **Comparisons.** Holding SPY throughout, and an equal-weight basket of the 23 ETFs rebalanced every session, both total return over the T-bill without costs. Statistics: Sharpe ratio of daily net excess returns × √252, with a 95% interval from 2,000 circular block-bootstrap draws (21-session blocks, seed 41); CAGR of total equity; annual volatility; maximum drawdown; average and peak gross exposure; trade count, win rate and average win ÷ average loss.
- **Verdict.** A system "works" if its net Sharpe over 2008–2026 has a 95% interval above zero. It "beats buy-and-hold" if its Sharpe is also above SPY's and the basket's over the same sessions.

## Execution and proof

1. `experiments/turtle/study.py` and `test_study.py`. Tests cover future-price invariance, N, stop and gap fills, unit adds and stop moves, the System 1 skip rule and its 55-session fallback, unit limits, the yearly sizing account and the T-bill accounting.
2. Run once offline from the frozen files. Publish the result whether or not a system works, without retuning.
