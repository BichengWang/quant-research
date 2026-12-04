# S&P 500 TD9 research batch

## Decision

Run the existing TD9 engine independently on every security in a dated roster. Start each security with the same cash and use its own observed trading history (subject to an optional common end date). Report actual dates, coverage and the metrics for each name. Do not call a current-membership replay a point-in-time S&P 500 backtest, and do not report averages of these accounts as returns on one portfolio.

![S&P 500 TD9 architecture: dated membership and authorized bars feed an offline ticker screen or a later shared-cash portfolio.](sp500-td9-architecture.svg)

## Inputs and data contract

- A dated constituent CSV is the universe of record. Keep `security_id`, original `symbol`, and the provider `price_symbol` distinct. A provider alias such as `BRK-B` must not erase a separate Berkshire share class. Import the issuer's dated SPY holdings export as an explicitly approximate universe when exact licensed index constituents are unavailable. Do not trim to 500 security rows if an index lists more than 500 through multiple share classes.
- Load authorized `day,open,close,adjusted_close,dividend` CSVs through the existing market reader. A benchmark calendar file (SPY by default) supplies expected trading sessions and the common reporting cut. The core batch is offline; do not add an automated bulk Yahoo importer without permission under [Yahoo's terms §2(d)(9)](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html). Use a documented API or downloaded files whose terms permit the use.
- Freeze the roster and accepted price bytes in a local, content-addressed snapshot. Record the source, roster date, request bounds, file SHA-256 hashes and every coverage state. Reuse unchanged immutable inputs; importing more prices produces a new snapshot, not edits to a prior run.
- Within each security's observed span, identify missing benchmark sessions. Do not synthesize missing prices or treat an incomplete week as a valid signal. Classify absent files, invalid files, gapped histories, early last bars, and insufficient history separately. Starting later than the benchmark does not prove IPO or inception coverage.
- Calculate signals on adjusted closes and execute at the next session/period open using the input trade prices. Credit explicit dividends once. Validate the provider's split basis before feeding events into the engine; do not combine total-return-adjusted fills with cash dividends.

## Implementation boundary

| Part | Responsibility |
|---|---|
| Universe import | Parse a dated roster, normalize provider aliases, reject ambiguous IDs or duplicate price mappings. |
| Snapshot builder | Validate each CSV against the calendar, record failures, and store inputs by hash. No network during replay. |
| Batch replay | Stream one security at a time. Reuse `td9.signals_at_open` and `engine.backtest`; keep sizing independent. |
| Report | Emit a manifest, coverage and metrics CSVs, fill ledger, and a static HTML report. Each roster member has one outcome row even when it cannot be scored. |

The first run uses the existing weekly 100% cash / 10% trim defaults as a research configuration. Freeze sizing for the cohort rather than fitting every name. Publish return, buy-and-hold return, CAGR, Sharpe, alpha, beta, max drawdown, and fill count. Benchmark each security against its own total-return series; label unequal horizons so ranks are not mistaken for like-for-like comparisons. Keep no-trade and unavailable metrics distinguishable from zero.

## Verification and later work

- Verify aliases and multiple share classes, cutoff dates, shorter histories, missing sessions, no-trade rows, and rejected inputs. A complete report reconciles `requested = scored + unscored`; the exact same snapshot and settings reproduce the report. Existing QQQ/SPY single-name results must remain unchanged.
- Run a coverage pilot, then the full dated roster. Report all names, not just those with data. If price entitlements or coverage are insufficient, show an incomplete run and do not claim that the full index was tested.
- Point-in-time research is a separate data mode: effective membership intervals, stable IDs across ticker changes, bars for delisted securities, and explicit acquisition/delisting cashflows. [S&P DJI](https://www.spglobal.com/spdji/en/indices/equity/sp-500/) identifies the index; historical constituent vendors such as [Algoseek](https://algoseek.com/index-components/) are one source of membership, not a substitute for the price and event histories.
- A later portfolio replay has one cash ledger, a per-name allocation cap, sells before buys and deterministic pro-rata allocation on simultaneous signals. Compare its equity curve against SPY total return. It cannot be derived from the independent-screen reports.
