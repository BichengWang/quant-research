"""Compare the portfolios published on the Autopilot copy-trading app, from saved copies of its public pages.

    python -m experiments.autopilot_portfolios.study <input-dir> --output pages/research/autopilot-portfolios

The input directory holds, for each portfolio key:
  json/<slug>.json   https://start.joinautopilot.com/strategies/<slug>.json
  perf/<key>.json    {"p": [...]}, the "performance" array embedded in
                     https://marketplace.joinautopilot.com/landing/<teamKey>/<key>
  ai-keys.json       keys listed on https://start.joinautopilot.com/strategies/ai-portfolios
Autopilot rejects scripted requests for the landing pages, so save them from a browser. Benchmark prices come from
Yahoo Finance.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

END = '2026-12-31'
FOUR = {'GPT': 63080, 'Claude': 950048, 'Grok': 568906, 'DeepSeek': 548932}
RALLIES = {'GPT': 988928, 'Claude': 989022, 'Grok': 989043}
RALLIES_START = '2026-04-01'
COLORS = {'GPT': '#0B7A5B', 'Claude': '#C2410C', 'Grok': '#1D4ED8', 'DeepSeek': '#9D2C8A', 'SPY': '#64748B'}


def yahoo(symbol):
    start = int(datetime(2022, 12, 14, tzinfo=timezone.utc).timestamp())
    end = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp())
    url = (f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
           f'?period1={start}&period2={end}&interval=1d&events=div')
    with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as response:
        result = json.load(response)['chart']['result'][0]
    days = pd.to_datetime(result['timestamp'], unit='s', utc=True).tz_convert('America/New_York').strftime('%Y-%m-%d')
    return pd.Series(result['indicators']['adjclose'][0]['adjclose'], index=days).dropna()


def levels(performance, sessions):
    """Growth of $1 on trading sessions, NaN before the portfolio started."""
    points = next(span for span in performance if span['span'] == 'ALL_TIME')['cumulativePerformance']
    return pd.Series({point['date'][:10]: 1 + point['return'] for point in points}).reindex(sessions)


def regression_t(y, x=None, lags=5):
    """Intercept and its Newey-West t-statistic."""
    X = np.column_stack([np.ones(len(y))] + ([] if x is None else [x]))
    inverse = np.linalg.inv(X.T @ X)
    beta = inverse @ X.T @ y
    scores = X * (y - X @ beta)[:, None]
    middle = scores.T @ scores
    for lag in range(1, lags + 1):
        gamma = scores[lag:].T @ scores[:-lag]
        middle += (1 - lag / (lags + 1)) * (gamma + gamma.T)
    return beta, beta[0] / np.sqrt((inverse @ middle @ inverse)[0, 0])


def max_drawdown(returns):
    growth = np.concatenate([[1], np.cumprod(1 + np.asarray(returns))])
    return float((growth / np.maximum.accumulate(growth) - 1).min())


def metrics(level, market):
    """Statistics of one portfolio over the sessions it has, beside SPY and QQQ on the same sessions."""
    level = level.dropna()
    returns = level.pct_change().dropna()
    bench = market.loc[level.index].pct_change().dropna()
    excess = returns - bench.BIL
    beta, t = regression_t(excess.to_numpy(), (bench.SPY - bench.BIL).to_numpy())
    return {'start': level.index[0], 'sessions': len(returns), 'return': level.iloc[-1] / level.iloc[0] - 1,
            'spy': (1 + bench.SPY).prod() - 1, 'qqq': (1 + bench.QQQ).prod() - 1,
            'max_drawdown': max_drawdown(returns), 'volatility': returns.std() * 252 ** .5,
            'sharpe': excess.mean() / returns.std() * 252 ** .5, 'beta': beta[1], 'alpha': beta[0] * 252, 'alpha_t': t}


def best_of_many(panel, market, draws=2000, block=10):
    """The largest SPY-alpha t-statistic in a panel, and how often luck alone produces one as large."""
    returns = panel.pct_change().iloc[1:]
    bench = market.loc[panel.index].pct_change().iloc[1:]
    X = np.column_stack([np.ones(len(returns)), bench.SPY - bench.BIL])
    Y = returns.sub(bench.BIL, axis=0).to_numpy()

    def statistics(Y, X):
        inverse = np.linalg.inv(X.T @ X)
        beta = inverse @ X.T @ Y
        residual = ((Y - X @ beta) ** 2).sum(0) / (len(Y) - 2)
        return beta[0] / np.sqrt(residual * inverse[0, 0]), beta[0]

    t, alpha = statistics(Y, X)
    null = Y - alpha
    rng = np.random.default_rng(1)
    n = len(Y)
    largest = []
    for _ in range(draws):
        starts = rng.integers(0, n, n // block + 1)
        rows = ((starts[:, None] + np.arange(block)) % n).ravel()[:n]
        largest.append(statistics(null[rows], X[rows])[0].max())
    return {'portfolios': panel.shape[1], 'best': int(panel.columns[t.argmax()]), 't': float(t.max()),
            'p': float(np.mean(np.array(largest) >= t.max()))}


def chart(panel, title):
    """Cumulative return lines labelled at their ends, as a standalone SVG."""
    width, height, left, right, top, bottom = 960, 410, 56, 160, 18, 36
    data = (panel / panel.iloc[0] - 1) * 100
    low, high = np.floor(data.min().min() / 10) * 10, np.ceil(data.max().max() / 10) * 10
    x = lambda i: left + i * (width - left - right) / (len(data) - 1)
    y = lambda v: top + (high - v) * (height - top - bottom) / (high - low)
    sign = lambda v: '−' if v < 0 else ''
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
           f'font-family="system-ui, sans-serif" font-size="14" fill="#495872"><title>{title}</title>'
           f'<rect width="{width}" height="{height}" fill="#fff"/>']
    step = 10 if high - low <= 60 else 20
    for v in np.arange(np.ceil(low / step) * step, high + 1, step):
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
                   f'stroke="{"#94A3B8" if v == 0 else "#E2E8F0"}"/>'
                   f'<text x="{left - 8}" y="{y(v) + 5:.1f}" text-anchor="end">{sign(v)}{abs(v):.0f}%</text>')
    months = [i for i in range(1, len(data)) if data.index[i][:7] != data.index[i - 1][:7]]
    for i in months[::2 if len(months) < 12 else 4]:
        if x(i) < width - right - 20:
            out.append(f'<text x="{x(i):.1f}" y="{height - 10}">{pd.Timestamp(data.index[i]):%b %Y}</text>')
    for name in sorted(data, key=lambda c: c != 'SPY'):
        points = ' '.join(f'{x(i):.1f},{y(v):.1f}' for i, v in enumerate(data[name]))
        dash = ' stroke-dasharray="5 4"' if name == 'SPY' else ''
        out.append(f'<polyline fill="none" stroke="{COLORS[name]}" stroke-width="{3.2 if name == "GPT" else 2}"{dash} '
                   f'stroke-linejoin="round" points="{points}"/>')
    previous = -np.inf
    for name in sorted(data, key=lambda c: -data[c].iloc[-1]):
        value = data[name].iloc[-1]
        previous = max(y(value), previous + 21)
        out.append(f'<text x="{width - right + 10}" y="{previous + 5:.1f}" font-size="16" font-weight="600" '
                   f'fill="{COLORS[name]}">{name} {sign(value) or "+"}{abs(value):.1f}%</text>')
    return ''.join(out) + '</svg>\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('inputs', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    market = pd.DataFrame({symbol: yahoo(symbol) for symbol in ('SPY', 'QQQ', 'BIL')}).loc[:END]
    defense = yahoo('SHLD')
    info = {m['portfolioKey']: m for m in (json.loads(p.read_text()) for p in sorted(args.inputs.glob('json/*.json')))}
    ai = set(json.loads((args.inputs / 'ai-keys.json').read_text()))
    book = pd.DataFrame({key: levels(json.loads((args.inputs / f'perf/{key}.json').read_text())['p'], market.index)
                         for key in info})

    def rows(panel):
        for key in panel:
            if panel[key].notna().sum() > 60:
                yield {'key': key, 'portfolio': info[key]['name'], 'pilot': info[key]['pilotName'],
                       'ai': key in ai, **metrics(panel[key], market)}

    since = pd.DataFrame(rows(book)).sort_values('return', ascending=False)
    year = pd.DataFrame(rows(book.loc['2025-12-31':].dropna(axis=1))).sort_values('return', ascending=False)
    four = book[list(FOUR.values())].set_axis(list(FOUR), axis=1).join(market[['SPY', 'QQQ']])
    windows, pairs = [], []
    for start, names in ((four.Claude.first_valid_index(), list(FOUR)),
                         (four.Grok.first_valid_index(), ['GPT', 'Grok', 'DeepSeek'])):
        panel = four.loc[start:, names + ['SPY', 'QQQ']]
        windows += [{'portfolio': name, **metrics(panel[name], market)} for name in panel]
        returns = panel.pct_change().dropna()
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                pairs.append({'start': start, 'a': a, 'b': b, 'correlation': returns[a].corr(returns[b]),
                              'difference_t': regression_t((returns[a] - returns[b]).to_numpy())[1]})

    both = pd.DataFrame({'y2025': book.loc['2025-12-31'] / book.loc['2024-12-31'] - 1,
                         'y2026': book.loc[END] / book.loc['2025-12-31'] - 1}).dropna()
    top = both.nlargest(len(both) // 5, 'y2025')
    change = lambda key, a, b: float(book[key][b] / book[key][a] - 1)
    war_start = book[100040].first_valid_index()
    listing = {name: {'listing': info[key]['performance']['allTime'], 'chart': float(book[key]['2026-12-28'] - 1)}
               for name, key in {**FOUR, 'Pelosi Tracker+': 8735, 'Citadel Tracker': 45607}.items()}
    summary = {
        'portfolios': len(info),
        'full_year_2026': {'portfolios': len(year), 'beat_spy': int((year['return'] > year.spy).sum()),
                           'ai': int(year.ai.sum()), 'ai_beat_spy': int((year.ai & (year['return'] > year.spy)).sum()),
                           'spy': float(year.spy.iloc[0]), 'largest_alpha_t': float(year.alpha_t.max())},
        'winners_of_2025': {'portfolios': len(both), 'top': len(top), 'top_2026': float(top.y2026.mean()),
                            'rest_2026': float(both.drop(top.index).y2026.mean())},
        'same_model_since_april': {name: {'dr_lira': change(FOUR[name], RALLIES_START, END),
                                          'rallies': change(key, RALLIES_START, END)} for name, key in RALLIES.items()},
        'rallies_chatgpt': {'to_june_30': change(RALLIES['GPT'], RALLIES_START, '2026-06-30'),
                            'after_june_30': change(RALLIES['GPT'], '2026-06-30', END),
                            'best_of_many': best_of_many(book.loc[RALLIES_START:].dropna(axis=1), market)},
        'defense_fund_shld': float(defense[END] / defense[war_start] - 1),
        'half_years': {name: {'first': change(key, '2025-12-31', '2026-06-30') if name != 'Claude' else None,
                              'second': change(key, '2026-06-30', END)} for name, key in FOUR.items()},
        'pairs': pairs,
        'all_time_on_2026_12_28': listing,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    since.round(4).to_csv(args.output / 'since-start.csv', index=False)
    year.round(4).to_csv(args.output / 'year-2026.csv', index=False)
    models = pd.DataFrame(windows).drop(columns='qqq')
    models.loc[models.portfolio == 'SPY', ['alpha', 'alpha_t']] = np.nan  # SPY against itself is rounding noise
    models.round(4).to_csv(args.output / 'four-models.csv', index=False)
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    for name, columns in (('since-march-2026', list(FOUR)), ('since-february-2025', ['GPT', 'Grok', 'DeepSeek'])):
        panel = four[columns + ['SPY']].dropna()
        (args.output / f'{name}.svg').write_text(chart(panel, f'Returns from {panel.index[0]} to {END}'))


if __name__ == '__main__':
    main()
