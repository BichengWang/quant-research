---
name: altair-tradingagents-eval
description: Rerun and republish this repo's backtest of the TradingAgents model ratings on altairworld.com (which AI model or model family picks stocks best). Use when asked to rerun, refresh or update the Altair / TradingAgents backtest, model leaderboard or family comparison.
---

# Refresh the TradingAgents backtest

The pipeline is `experiments/altair_tradingagents/study.py` (`--help` lists its commands). It needs network access to Altair's free MCP endpoint and Yahoo Finance; no keys.

1. Branch from `origin/main`.
2. `python3 -m experiments.altair_tradingagents.study refresh`. It downloads every published decision, replays them through yesterday's close, writes `pages/research/altair-tradingagents/`, regenerates the article's tables, rebuilds the page and prints how each family's and model's result moved. Use `--end YYYY-MM-DD` for another last price date.
3. Rewrite the prose of `docs/spikes/altair-tradingagents.md` to the new results: the lead, the bullets under each table, the trades section and the limits. Never edit a table by hand; `run` regenerates them. Take every figure from the page's `summary.json`, `families.csv`, `family_monthly.csv`, `family_models.csv`, `family_head_to_head.csv`, `models.csv`, `head_to_head.csv`, `targets.csv` or `trades.csv`.
4. Update the study's row in `README.md` and its date in `pages/index.html`.
5. Verify, all green: `python3 -m experiments.altair_tradingagents.verify` (independent share-and-cash replay of every book; any mismatch is an engine bug, fix it before publishing), `python3 -m experiments.altair_tradingagents.study check`, `uv run scripts/build_spike_pages.py`, `uv run scripts/build_spike_pages.py --check`, `python3 -m unittest tests.experiments.test_altair_tradingagents`, `uvx ruff check experiments/altair_tradingagents tests/experiments`.
6. Commit only the study's files and open the PR with `--label auto-merge`.

## Reading the results

- Lead with families over their common window ("Since" column): it is the only book comparison over the same days.
- Call one forecaster better only when its head-to-head 95% interval excludes zero; otherwise say they tie.
- Rank on capped books against the universe, not SPY: most calls are Underweight, so beating SPY needs no stock picking.
- Name any book whose biggest trade made more than half its total.
- The page is public: state results only, and keep the closing not-advice disclaimer.
