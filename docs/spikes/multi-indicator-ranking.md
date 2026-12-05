# Weekly stock ranking with LightGBM

Do Altair's price, breadth, and market indicators improve weekly stock selection beyond TD9 and RSI after trading costs? The proposed experiment fits one LightGBM regressor across all eligible securities and years in each training window. Start with historical S&P 500 constituents. A broader US equity universe can use the same pipeline once its membership and delisting histories are available.

```mermaid
flowchart TD
    A[Frozen market data and membership] --> B[Daily numeric features]
    A --> C[Weekly open-to-open return labels]
    B --> D[Weekly decision rows]
    D --> E[Walk-forward training]
    C --> E
    E --> F[Model fitted on earlier weeks]
    D --> G[Score each eligible stock]
    F --> G
    G --> H[Rank stocks and assign weights]
    H --> I[Replay one shared portfolio]
```

## Historical inputs

Extend the existing snapshot with membership intervals, effective-dated ticker aliases, corporate actions, terminal proceeds for delistings, and publication times for market series. Use the stable security ID throughout. Include a security on each decision date when it was an eligible member, even if it later left the index. The current dated roster supports a prototype subject to survivorship bias. [Snapshot design](../sp500-td9-design.md)

Set the weekly decision cutoff after the final exchange session closes and before the next open. Fix the exact cutoff in the run manifest. Join only observations available by that instant, using the data vintage then available for revised series. Carry indicator history from before a security joined the universe when prices are available. Record missing observations as nulls and report coverage by feature and year.

## Daily numeric features

Store one Parquet row per security and session. Version each feature's formula, units, price basis, warm-up, and gap rule. Compute market-wide series once per date and join them to each eligible stock. Their value to a ranking model comes from how ticker signals behave under different market conditions.

| Scope | Features |
|---|---|
| Ticker setup | Signed daily and completed-weekly TD9 counts. A close below the close four periods earlier extends a negative count, a higher close extends a positive count, and equality resets it. Add flags for the first close at −9 and +9. |
| Ticker momentum and risk | Altair RSI(2), Wilder RSI(14), percentage distance from the 200-session average, 12-month return, drawdown from the 52-week high, and 20-session realized volatility divided by its one-year level. |
| Index and market | Index-specific implied volatility and variance risk premium, VIX divided by three-month VIX, Fear & Greed, HYG/IEF relative to its 50-session average, and the 10-year minus 3-month Treasury yield spread. |
| Breadth | Share of eligible stocks above their own 20-session average and shares first reaching buy-9 or sell-9. Record the eligible and observed counts for each measure. For Altair's S&P 500 sector aggregate, sum the 11 sector percentages using sector membership as of that date. |

Check local values against Altair's published readings on matched dates. Its ticker factors use split-adjusted closes, while the current TD9 replay uses the input adjusted close. Make that convention explicit in each comparison. Compare the weekly feature only after the week closes. Rebuild historical breadth from the members on each date because Altair's published history uses current constituents. [Altair methodology](https://altairworld.com/indicators) · [Indicator definitions](https://altairworld.com/api/market/indicators) · [Existing TD9 calculation](../../strategy_backtesting/td9.py)

## Target and walk-forward training

Sample the daily panel at the weekly cutoff. For each eligible stock, measure total return from the next session's open to the following weekly rebalance open, including dividends or terminal proceeds. Subtract the equal-weight return of that decision week's universe over the same interval. A Monday holiday moves the entry to Tuesday's open. Store the entry and exit timestamps alongside each label. If an outcome is unresolved, flag the affected benchmark week and report it explicitly. Dropping the security would silently change the benchmark.

Keep all tickers for a given week in the same fold. Expand the training window over time and admit a training row only once its outcome is known before the next decision cutoff. Estimate the model on historical rows and save its score for every eligible stock in the next evaluation window. Use validation weeks to select tree size, minimum observations per leaf, and boosting rounds by mean weekly Spearman correlation between predictions and realized returns. Freeze the settings, feature list, and portfolio rule before evaluating the final chronological holdout. [LightGBM parameters](https://lightgbm.readthedocs.io/en/stable/Parameters.html)

## Portfolio comparison

At each rebalance, target equal weights in the top 10% by score. Resolve score ties by stable security ID. Execute at the next open using one cash ledger, sell before buying, and apply the existing whole-share, fee, slippage, and dividend conventions. Record skipped fills and uninvested cash. The existing batch allocates starting cash independently to each stock, so a shared-cash replay is a separate deliverable. [Batch design](../sp500-td9-design.md)

Run four comparisons over identical dates and eligible names. The equal-weight universe is the benchmark. A 12-month momentum rank, LightGBM with TD9 and RSI, and LightGBM with the full feature set each use the same top-decile allocation. Report weekly rank correlation for the ranked strategies, plus net excess return, turnover, exposure, drawdown, and coverage by year for the portfolio comparison.

## Build order and acceptance checks

1. **Historical panel.** Freeze the inputs and materialize the daily features. Rebuilding from inputs truncated at a decision cutoff must reproduce that day's feature row. Check a holiday-shortened week, a membership change, a missing session, and a TD9 run that extends past nine.
2. **Walk-forward scores.** Materialize labels separately from features. Verify each fold's training outcomes were known at scoring time. Save fold boundaries, parameters, feature versions, snapshot hash, code revision, and out-of-sample predictions so the comparison can be rerun.
3. **Shared portfolio.** Replay all four strategies on the same snapshot and reconcile cash, holdings, fees, dividends, and terminal proceeds to daily equity. Use the untouched holdout to report what the additional indicators contributed after costs.
