"""Test four stock-market strategies on years their authors did not see (docs/stock-strategies-protocol.md).

Every rule, parameter, cost, window and gate is fixed by the protocol; nothing here is tuned.

    python -m experiments.stock_strategies.study --archive data/sp500-source --fetch \
        --raw data/stock-strategies/raw --output data/stock-strategies/run
"""

import argparse
import csv
import functools
import json
import re
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.market_state.daily import file_digest
from experiments.new_strategies.study import (decile_weights, holm, load_archive, month_position, stock_book,
                                              verdict, window)
from experiments.sharpe_scan.study import (bootstrap_draws, fetch, lagged, load_yahoo, raw_path, sharpe, summarize,
                                           t_bill, weighted)
from experiments.weekly_indicators.study import ARCHIVE_HASHES

SYMBOLS = ('SPY', 'SSO', 'UPRO', '^GSPC', '^IRX')
END = pd.Timestamp('2026-11-30')
ETF_BP = 2.0
READ_FROM = pd.Timestamp('2005-01-01')   # a year of closes before the first momentum ranks and dividend months
INSIDER_PAGE = 'https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets'
SEC_AGENT = 'quant-research study bichengwang17@gmail.com'
QUARTERS = ('2006q1', '2026q3')
MIN_LEG = 5
TARGET_VOL, VOL_WINDOW = 0.12, 126
CANDIDATES = ('leveraged_trend', 'insider_opportunistic', 'dividend_month', 'managed_momentum')
LABELS = {'leveraged_trend': '2× S&P 500 above its 200-day average',
          'insider_opportunistic': 'Opportunistic insider buys minus sells',
          'dividend_month': 'Predicted dividend months minus other payers',
          'managed_momentum': 'Momentum scaled to 12% volatility'}
WINDOWS = {  # candidate: (test window, earlier replication window)
    'leveraged_trend': (('2015-11-02', END), ('2006-07-01', '2015-10-31')),
    'insider_opportunistic': (('2009-02-01', '2026-10-31'), None),
    'dividend_month': (('2012-01-01', END), ('2007-01-01', '2011-12-31')),
    'managed_momentum': (('2012-01-01', END), ('2008-01-01', '2011-12-31')),
}


# ---------------------------------------------------------------- insider trades (Cohen, Malloy and Pomorski 2012)

def insider_urls():
    """Download links of the SEC's quarterly insider data sets in the protocol's range."""
    request = urllib.request.Request(INSIDER_PAGE, headers={'User-Agent': SEC_AGENT})
    page = urllib.request.urlopen(request, timeout=60).read().decode()
    links = set(re.findall(r'href="([^"]*/(\d{4}q[1-4])_form345\.zip)"', page))
    return {quarter: 'https://www.sec.gov' + path for path, quarter in sorted(links, key=lambda link: link[1])
            if QUARTERS[0] <= quarter <= QUARTERS[1]}


def read_quarter(path):
    """Open-market purchases and sales of more than zero shares from original Form 4 filings, one row per owner."""
    with zipfile.ZipFile(path) as archive:
        def table(name, columns):
            with archive.open(name) as source:
                return pd.read_csv(source, sep='\t', dtype=str, usecols=columns, quoting=csv.QUOTE_NONE,
                                   keep_default_na=False)
        filings = table('SUBMISSION.tsv', ['ACCESSION_NUMBER', 'FILING_DATE', 'DOCUMENT_TYPE', 'ISSUERCIK',
                                           'ISSUERTRADINGSYMBOL'])
        owners = table('REPORTINGOWNER.tsv', ['ACCESSION_NUMBER', 'RPTOWNERCIK'])
        trades = table('NONDERIV_TRANS.tsv', ['ACCESSION_NUMBER', 'TRANS_DATE', 'TRANS_CODE', 'TRANS_SHARES',
                                              'TRANS_ACQUIRED_DISP_CD'])
    shares = pd.to_numeric(trades.TRANS_SHARES, errors='coerce')
    open_market = (((trades.TRANS_CODE == 'P') & (trades.TRANS_ACQUIRED_DISP_CD == 'A'))
                   | ((trades.TRANS_CODE == 'S') & (trades.TRANS_ACQUIRED_DISP_CD == 'D')))
    trades = trades.loc[open_market & shares.gt(0)]
    merged = (trades.merge(filings.loc[filings.DOCUMENT_TYPE == '4'], on='ACCESSION_NUMBER')
              .merge(owners, on='ACCESSION_NUMBER'))
    return pd.DataFrame({
        'filed': pd.to_datetime(merged.FILING_DATE, format='%d-%b-%Y'),
        'traded': pd.to_datetime(merged.TRANS_DATE, format='%d-%b-%Y', errors='coerce'),
        'issuer': merged.ISSUERCIK.str.lstrip('0'), 'symbol': merged.ISSUERTRADINGSYMBOL,
        'owner': merged.RPTOWNERCIK.str.lstrip('0'), 'buy': merged.TRANS_CODE.eq('P'),
    })


def dated(trades):
    """Trades whose transaction date falls between 2003 and their filing date; others are typos or unparsed."""
    return trades.loc[trades.traded.between(pd.Timestamp('2003-01-01'), trades.filed)]


def classify(trades):
    """Opportunistic (True) or routine (False) for each insider-year that can be classified.

    An insider is one owner at one issuer. Classified in year Y if it traded in each of Y-3, Y-2 and Y-1;
    routine if one calendar month had a trade in all three of those years.
    """
    months = pd.DataFrame({'insider': trades.owner + '|' + trades.issuer, 'year': trades.traded.dt.year,
                           'bit': np.left_shift(1, trades.traded.dt.month.to_numpy() - 1)}).drop_duplicates()
    # Distinct month bits: their sum is their bitwise OR, one bit per month traded.
    masks = months.groupby(['insider', 'year']).bit.sum().unstack(fill_value=0)
    masks = masks.reindex(columns=range(masks.columns.min(), masks.columns.max() + 2), fill_value=0)
    years = list(masks.columns[3:])
    rows = []
    for year in years:
        past = [masks[year - k] for k in (1, 2, 3)]
        classified = past[0].gt(0) & past[1].gt(0) & past[2].gt(0)
        rows.append((past[0] & past[1] & past[2]).eq(0)[classified])
    out = pd.concat(rows, keys=years, names=['year', 'insider']).swaplevel().sort_index()
    return out.rename('opportunistic')


@functools.lru_cache(maxsize=None)
def symbol_tokens(symbol):
    """Ticker candidates in a filing's free-text issuer symbol, with dots read as dashes."""
    text = re.sub(r'\b(NYSE|NASDAQ|AMEX|NYSE MKT|NYSEMKT|OTCBB|OTC)\s*:', ' ', str(symbol).upper())
    text = re.sub(r'\(.*?\)|N/A|\[|\]|"', ' ', text)
    return frozenset({token.replace('.', '-').strip('-') for token in re.split(r'[,;/\s]+', text)
                      if token and token != 'AND'} - {''})


def roster_bases(roster):
    """Map each roster ticker without its delisting-date suffix (e.g. AAL-199702) to the ticker."""
    return {re.sub(r'-\d{6}$', '', ticker): ticker for ticker in roster}


def match(symbol, issuer, bases, issuer_tokens):
    """Roster tickers named by a filing's symbol, else by any symbol its issuer used."""
    found = {bases[token] for token in symbol_tokens(symbol) if token in bases}
    return found or {bases[token] for token in issuer_tokens.get(issuer, ()) if token in bases}


def insider_weights(trades, opportunistic, close, rosters):
    """At each month's last session, long members with opportunistic purchases filed that month, short sales."""
    keys = pd.MultiIndex.from_arrays([trades.owner + '|' + trades.issuer, trades.traded.dt.year])
    flag = opportunistic.reindex(keys).eq(True).to_numpy()   # unclassified insiders are NaN: not opportunistic
    signals = trades.loc[flag, ['filed', 'issuer', 'symbol', 'buy']]
    signals = signals.assign(month=signals.filed.dt.to_period('M')).drop_duplicates(['month', 'issuer', 'symbol', 'buy'])
    issuer_tokens = trades.groupby('issuer').symbol.agg(lambda s: set().union(*map(symbol_tokens, s.unique())))
    sessions = close.index
    _, from_end = month_position(sessions)
    rows, audit, by_month = {}, [], dict(tuple(signals.groupby('month')))
    for day in sessions[(from_end == 1).to_numpy()]:
        roster_date = rosters.index.asof(day)
        if pd.isna(roster_date):
            continue
        valid = close.loc[day].dropna().index
        bases = roster_bases([t for t in rosters.loc[roster_date] if t in valid])
        legs, matched = {True: set(), False: set()}, 0
        month = by_month.get(day.to_period('M'))
        for row in (month.itertuples() if month is not None else ()):
            found = match(row.symbol, row.issuer, bases, issuer_tokens)
            matched += bool(found)
            legs[row.buy] |= found
        row = pd.Series(0.0, index=close.columns)
        live = len(legs[True]) >= MIN_LEG and len(legs[False]) >= MIN_LEG
        if live:
            row[list(legs[True])] += 0.5 / len(legs[True])
            row[list(legs[False])] -= 0.5 / len(legs[False])
        rows[day] = row
        audit.append({'date': day, 'buys': len(legs[True]), 'sells': len(legs[False]), 'held': live,
                      'signals': 0 if month is None else len(month), 'matched': matched})
    return pd.DataFrame(rows).T.reindex(sessions).ffill(), pd.DataFrame(audit).set_index('date')


# ---------------------------------------------------------------- dividend months (Hartzmark and Solomon 2013)

def dividend_weights(dividends, close, rosters):
    """At each month's last session, long members predicted to pay next month, short the other payers."""
    sessions = close.index
    month = sessions.to_period('M')
    paid = dividends.fillna(0).gt(0).groupby(month).any()
    # Decided at the end of month p for month p+1: paid in p+1-3, -6, -9 or -12, i.e. p-2, p-5, p-8 or p-11.
    predicted = paid.shift(2, fill_value=False) | paid.shift(5, fill_value=False) | paid.shift(8, fill_value=False) \
        | paid.shift(11, fill_value=False)
    payer = paid.astype(int).rolling(12).max().fillna(0).gt(0)
    known = pd.Series(np.arange(len(paid)) >= 11, index=paid.index)   # a full year of dividend history
    _, from_end = month_position(sessions)
    rows = {}
    for day in sessions[(from_end == 1).to_numpy()]:
        p = day.to_period('M')
        roster_date = rosters.index.asof(day)
        if pd.isna(roster_date) or not known[p]:
            continue
        members = close.loc[day, [t for t in rosters.loc[roster_date] if t in close.columns]].dropna().index
        long = members[predicted.loc[p, members].to_numpy()]
        short = members[(payer.loc[p, members] & ~predicted.loc[p, members]).to_numpy()]
        row = pd.Series(0.0, index=close.columns)
        if len(long) and len(short):
            row[long] = 0.5 / len(long)
            row[short] = -0.5 / len(short)
        rows[day] = row
    return pd.DataFrame(rows).T.reindex(sessions).ffill()


# ---------------------------------------------------------------- managed momentum (Barroso and Santa-Clara 2015)

def momentum_scores(close):
    """Return from 252 to 21 sessions before each month's last session, with closes at all three dates."""
    _, from_end = month_position(close.index)
    score = (close.shift(21) / close.shift(252) - 1).where(close.notna())
    monthly = score.loc[(from_end == 1).to_numpy()]
    monthly.index = monthly.index.to_period('M')
    return monthly


def managed(weights, gross):
    """Scale each month's weights by 12% ÷ the unscaled book's realized volatility over the previous 126 sessions."""
    volatility = np.sqrt(252 * (gross ** 2).rolling(VOL_WINDOW).mean())
    _, from_end = month_position(weights.index)
    decided = weights.index[(from_end == 1).to_numpy() & weights.notna().any(axis=1).to_numpy()]
    # Each decision's scale holds until the next; a decision without 126 sessions of history holds nothing.
    scale = (TARGET_VOL / volatility).loc[decided].reindex(weights.index, method='ffill')
    return weights.mul(scale, axis=0)


# ---------------------------------------------------------------- leverage rotation (Gayed and Bilello 2016)

def trend_weights(index_close, available):
    """1 when the index closed above its 200-day average, else 0; NaN before the fund or the average exists."""
    average = index_close.rolling(200).mean()
    return (index_close > average).astype(float).where(average.notna() & available)


# ---------------------------------------------------------------- books

def equal_weight(close, rosters):
    """Every valid member equally weighted, reset at each month's last session."""
    _, from_end = month_position(close.index)
    rows = {}
    for day in close.index[(from_end == 1).to_numpy()]:
        roster_date = rosters.index.asof(day)
        if pd.isna(roster_date):
            continue
        members = close.loc[day, [t for t in rosters.loc[roster_date] if t in close.columns]].dropna().index
        rows[day] = pd.Series(1.0 / len(members), index=members).reindex(close.columns, fill_value=0.0)
    return pd.DataFrame(rows).T.reindex(close.index).ffill()


def books(bars, close, weights, lag):
    """The four candidates' daily books on the SPY calendar, with weights applied `lag` sessions late."""
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    rf = t_bill(bars['^IRX'].close, calendar)
    returns = pd.DataFrame({s: bars[s].adj_close.reindex(calendar) for s in ('SSO',)}).pct_change(fill_method=None)
    out = {'leveraged_trend': weighted(lagged(weights['leveraged_trend'], lag), returns, rf, ETF_BP)}
    for name in CANDIDATES[1:]:
        out[name] = stock_book(close, lagged(weights[name], lag)).reindex(calendar)
    return out


def extras(bars, close, rosters, weights, unscaled):
    """Descriptive books: benchmarks, the 3× rotation, long legs and unscaled momentum."""
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    rf = t_bill(bars['^IRX'].close, calendar)
    adj = pd.DataFrame({s: bars[s].adj_close.reindex(calendar) for s in ('SPY', 'SSO', 'UPRO')})
    returns = adj.pct_change(fill_method=None)
    stock_rf = rf.reindex(close.index)
    hold = lambda s: weighted(pd.DataFrame({s: 1.0}, index=calendar).where(adj[[s]].notna()), returns[[s]], rf, ETF_BP)
    out = {'spy': hold('SPY'), 'sso_hold': hold('SSO'),
           'upro_trend': weighted(trend_weights(bars['^GSPC'].close.reindex(calendar), adj.UPRO.notna()).to_frame('UPRO'),
                                  returns[['UPRO']], rf, ETF_BP),
           'equal_weight': stock_book(close, equal_weight(close, rosters), stock_rf).reindex(calendar),
           'unscaled_momentum': unscaled.reindex(calendar)}
    for name in CANDIDATES[1:]:
        out[f'{name}_long'] = stock_book(close, 2 * weights[name].clip(lower=0), stock_rf).reindex(calendar)
    return out


# ---------------------------------------------------------------- statistics

def net(book, multiple=1.0):
    return (book.gross - multiple * book.cost).dropna()


def statistic(book, benchmark=None, multiple=1.0):
    x = net(book, multiple)
    return sharpe(x) if benchmark is None else sharpe(x) - sharpe(net(benchmark).reindex(x.index))


def total_cagr(book, rf):
    """Compound annual total return: the excess return plus the T-bill."""
    x = (book.gross - book.cost).dropna()
    years = (x.index[-1] - x.index[0]).days / 365.25
    return float((1 + x + rf.reindex(x.index)).prod() ** (1 / years) - 1)


def evaluate(primary, late, extra, rf):
    rows, yearly, gates, raw_p = [], [], {}, {}
    described = {'leveraged_trend': ('spy', 'sso_hold', 'upro_trend'),
                 'insider_opportunistic': ('insider_opportunistic_long', 'equal_weight'),
                 'dividend_month': ('dividend_month_long', 'equal_weight'),
                 'managed_momentum': ('unscaled_momentum', 'managed_momentum_long', 'equal_weight')}
    for name in CANDIDATES:
        benchmark = extra['spy'] if name == 'leveraged_trend' else None
        for label, bounds in zip(('test', 'check'), WINDOWS[name], strict=True):
            if bounds is None:
                continue
            part = window(primary[name], bounds)
            cases = {'net': (part, 1), 'gross': (part, 0), 'double_cost': (part, 2),
                     'one_session_late': (late[name].reindex(part.index), 1)}
            cases |= {case: (extra[case].reindex(part.index), 1) for case in described[name]}
            for case, (book, multiple) in cases.items():
                row = summarize(book, multiple)
                rows.append({'candidate': name, 'window': label, 'case': case} | row
                            | {'total_cagr': total_cagr(book, rf) if multiple == 1 else np.nan})
            for year, values in net(part).groupby(net(part).index.year):
                if len(values) >= 20:
                    yearly.append({'candidate': name, 'window': label, 'year': year, 'sessions': len(values),
                                   'sharpe': sharpe(values), 'excess_return': values.mean() * 252})
            if label != 'test':
                continue
            x = net(part)
            draws = bootstrap_draws(x.to_numpy() if benchmark is None else
                                    np.column_stack([x, net(benchmark).reindex(x.index)]))
            if benchmark is not None:
                draws = draws[:, 0] - draws[:, 1]
            raw_p[name] = float((draws <= 0).mean())
            gates[name] = {'start': x.index[0].date().isoformat(), 'end': x.index[-1].date().isoformat(),
                           'statistic': 'Sharpe minus SPY Sharpe' if benchmark is not None else 'Sharpe',
                           'value': statistic(part, benchmark), 'interval_95': list(np.percentile(draws, [2.5, 97.5])),
                           'p': raw_p[name], 'double_cost_value': statistic(part, benchmark, 2),
                           'late_value': statistic(late[name].reindex(part.index), benchmark)}
    adjusted = holm(raw_p)
    for name, gate in gates.items():
        gate['holm_p'] = adjusted[name]
        gate['verdict'] = verdict({'sharpe': gate['value'], 'interval_95': gate['interval_95'], 'holm_p': gate['holm_p'],
                                   'double_cost_sharpe': gate['double_cost_value'], 'late_sharpe': gate['late_value'],
                                   'hold_sharpe': None})
    return pd.DataFrame(rows), pd.DataFrame(yearly), gates


def correlations(primary, extra):
    nets = {name: net(window(primary[name], WINDOWS[name][0])) for name in CANDIDATES}
    nets['spy'] = net(extra['spy']).loc[min(x.index[0] for x in nets.values()):END]
    return pd.DataFrame(nets).corr(min_periods=250)


def figure(primary, extra, gates, rf, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    for ax, name in zip(axes.flat, CANDIDATES, strict=True):
        part = window(primary[name], WINDOWS[name][0])
        lines = [('Rule, net', part, 'tab:blue')]
        if name == 'leveraged_trend':
            lines += [('SPY', extra['spy'].reindex(part.index), 'black'),
                      ('SSO held', extra['sso_hold'].reindex(part.index), 'gray')]
        if name == 'managed_momentum':
            lines += [('Unscaled momentum', extra['unscaled_momentum'].reindex(part.index), 'gray')]
        for label, book, color in lines:
            x = net(book)
            growth = (1 + x + (rf.reindex(x.index) if name == 'leveraged_trend' else 0)).cumprod()
            ax.plot(growth, color=color, lw=1.2 if label == 'Rule, net' else 1.0, label=label)
        gate = gates[name]
        what = 'Sharpe minus SPY' if name == 'leveraged_trend' else 'Sharpe'
        ax.set_title(f"{LABELS[name]}\n{what} {gate['value']:.2f}: {gate['verdict']}", fontsize=10)
        ax.axhline(1, color='black', lw=0.6)
        if name == 'leveraged_trend':
            ax.set_yscale('log')
            ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
            ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'\\${v:.2f}'))
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator(2))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%Y'))
        ax.tick_params(labelsize=8)
        ax.grid(alpha=0.3)
        if len(lines) > 1:
            ax.legend(fontsize=7, frameon=False, loc='upper left')
    fig.suptitle('Growth of \\$1 over each test window after costs: total return for the 2× rule, '
                 'excess of T-bills for the long-short books', fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- run

def fetch_inputs(raw):
    raw.mkdir(parents=True, exist_ok=True)
    for symbol in SYMBOLS:
        fetch(symbol, end=END.date()).to_csv(raw_path(raw, symbol), index=False)
    folder = raw / 'insider'
    folder.mkdir(exist_ok=True)
    for quarter, url in insider_urls().items():
        target = folder / f'{quarter}_form345.zip'
        if not target.exists():
            request = urllib.request.Request(url, headers={'User-Agent': SEC_AGENT})
            target.write_bytes(urllib.request.urlopen(request, timeout=300).read())
            time.sleep(0.2)  # SEC fair-access rate


def insider_files(raw):
    files = sorted((raw / 'insider').glob('*_form345.zip'))
    quarters = [f.name[:6] for f in files]
    expected = pd.period_range(QUARTERS[0].replace('q', 'Q'), QUARTERS[1].replace('q', 'Q'), freq='Q')
    if quarters != [f'{p.year}q{p.quarter}' for p in expected]:
        raise FileNotFoundError(f'{raw / "insider"}: expected every quarter {QUARTERS[0]}-{QUARTERS[1]}; run --fetch')
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--archive', type=Path, required=True, help='directory with the S&P 500 archive files')
    parser.add_argument('--raw', type=Path, default=Path('data/stock-strategies/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/stock-strategies/run'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Yahoo and SEC inputs first')
    args = parser.parse_args()

    if args.fetch:
        fetch_inputs(args.raw)
    bars = load_yahoo(args.raw, SYMBOLS)
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    if calendar[-1] != END:
        raise ValueError(f'SPY ends on {calendar[-1].date()}, not {END.date()}')
    rf = t_bill(bars['^IRX'].close, calendar)
    files = insider_files(args.raw)
    read = pd.concat([read_quarter(f) for f in files], ignore_index=True)
    trades = dated(read)
    opportunistic = classify(trades)
    frames, rosters = load_archive(args.archive, calendar[calendar >= READ_FROM], columns=('adj_close', 'dividends'))
    close = frames['adj_close']

    insider, insider_audit = insider_weights(trades, opportunistic, close, rosters)
    momentum, coverage = decile_weights(momentum_scores(close), close.index, rosters)
    unscaled = stock_book(close, momentum)
    weights = {'leveraged_trend': trend_weights(bars['^GSPC'].close.reindex(calendar),
                                                bars['SSO'].adj_close.reindex(calendar).notna()).to_frame('SSO'),
               'insider_opportunistic': insider,
               'dividend_month': dividend_weights(frames['dividends'], close, rosters),
               'managed_momentum': managed(momentum, unscaled.gross)}
    primary, late = books(bars, close, weights, 0), books(bars, close, weights, 1)
    extra = extras(bars, close, rosters, weights, unscaled)
    metrics, yearly, gates = evaluate(primary, late, extra, rf)

    test = insider_audit.loc[slice(*WINDOWS['insider_opportunistic'][0])]
    classes = opportunistic.groupby(level='year').agg(['size', 'sum'])
    audit = {
        'insider': {'months': len(test), 'held_months': int(test.held.sum()),
                    'median_buys': float(test.buys.median()), 'median_sells': float(test.sells.median()),
                    'signals': int(test.signals.sum()), 'matched_signals': int(test.matched.sum()),
                    'trades_read': len(read), 'trades_dropped_for_dates': len(read) - len(trades),
                    'classified_insiders_by_year': {int(y): {'classified': int(r['size']), 'opportunistic': int(r['sum'])}
                                                    for y, r in classes.iterrows()}},
        'momentum_ranked_roster_share': float(coverage.loc['2012-01-01':END].mean()),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(args.output / 'metrics.csv', index=False, float_format='%.6g')
    yearly.to_csv(args.output / 'yearly.csv', index=False, float_format='%.6g')
    insider_audit.to_csv(args.output / 'insider_months.csv')
    pd.DataFrame({name: book.gross - book.cost for name, book in primary.items()}).rename_axis('date').to_csv(
        args.output / 'daily_net.csv', float_format='%.8g')
    correlations(primary, extra).to_csv(args.output / 'correlation.csv', float_format='%.3f')
    figure(primary, extra, gates, rf, args.output / 'test.png')
    summary = {
        'protocol': 'docs/stock-strategies-protocol.md',
        'inputs': {symbol: {'file': raw_path(args.raw, symbol).name, 'sha256': file_digest(raw_path(args.raw, symbol)),
                            'first': bars[symbol].index[0].date().isoformat(),
                            'last': bars[symbol].index[-1].date().isoformat()} for symbol in SYMBOLS},
        'insider_files': {f.name: file_digest(f) for f in files},
        'archive_sha256': ARCHIVE_HASHES,
        'audit': audit,
        'gates': gates,
    }
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2, default=float) + '\n')
    view = metrics.query("case not in ('gross', 'double_cost', 'one_session_late')").set_index(
        ['candidate', 'window', 'case'])[['start', 'end', 'sharpe', 'excess_return', 'volatility', 'max_drawdown',
                                          'total_cagr', 'exposure', 'turnover']]
    print(view.to_string(float_format=lambda x: f'{x:,.3f}'))
    print(json.dumps(gates, indent=1, default=float))


if __name__ == '__main__':
    main()
