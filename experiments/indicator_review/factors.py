"""Factor and anomaly returns before and after 2015, from the published primary datasets.

Downloads Ken French, AQR and Open Source Asset Pricing files once, freezes them under `--raw`,
and writes per-period statistics. Every return is gross of trading costs.

    python -m experiments.indicator_review.factors --fetch
"""

import argparse
import json
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

from experiments.market_state.daily import file_digest

FRENCH = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
AQR = 'https://www.aqr.com/-/media/AQR/Documents/Insights/Data-Sets/'
OSAP = 'https://huggingface.co/datasets/OpenSourceAP/CrossSection/resolve/main/'
SOURCES = {
    'ff5.zip': FRENCH + 'F-F_Research_Data_5_Factors_2x3_CSV.zip',
    'mom.zip': FRENCH + 'F-F_Momentum_Factor_CSV.zip',
    'st_rev.zip': FRENCH + 'F-F_ST_Reversal_Factor_CSV.zip',
    'lt_rev.zip': FRENCH + 'F-F_LT_Reversal_Factor_CSV.zip',
    'dev5.zip': FRENCH + 'Developed_5_Factors_CSV.zip',
    'dev_mom.zip': FRENCH + 'Developed_Mom_Factor_CSV.zip',
    'tsmom.xlsx': AQR + 'Time-Series-Momentum-Factors-Monthly.xlsx',
    'qmj.xlsx': AQR + 'Quality-Minus-Junk-Factors-Monthly.xlsx',
    'bab.xlsx': AQR + 'Betting-Against-Beta-Equity-Factors-Monthly.xlsx',
    'osap_returns.parquet': OSAP + 'Portfolios/Full%20Sets%20OP/PredictorLSretWide.parquet',
    'osap_signals.csv': OSAP + 'SignalDoc.csv',
}
PERIODS = {'1963-2014': ('1963-07', '2014-12'), '2015-2026': ('2015-01', '2026-12'),
           '2020-2026': ('2020-01', '2026-12')}


def fetch(raw):
    raw.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        request = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urlopen(request, timeout=120) as response:
            (raw / name).write_bytes(response.read())


def french(path):
    """The first monthly table of a Ken French zip, in decimals, indexed by month."""
    with zipfile.ZipFile(path) as archive:
        lines = archive.read(archive.namelist()[0]).decode('latin-1').splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(','))
    columns = [c.strip() for c in lines[start].split(',')[1:]]
    rows = {}
    for line in lines[start + 1:]:
        cells = [c.strip() for c in line.split(',')]
        if not (len(cells[0]) == 6 and cells[0].isdigit()):
            break
        rows[pd.Period(f'{cells[0][:4]}-{cells[0][4:]}', 'M')] = [float(c) / 100 for c in cells[1:]]
    return pd.DataFrame.from_dict(rows, orient='index', columns=columns)


def aqr(path, sheet, columns):
    """Monthly columns from an AQR workbook, whose table starts below a row that reads DATE."""
    table = pd.read_excel(path, sheet_name=sheet, header=None)
    header = next(i for i in range(len(table))
                  if table.iloc[i, 1:].astype(str).isin(columns).any())
    body = table.iloc[header + 1:].copy()
    body.columns = ['date'] + [str(c).strip() for c in table.iloc[header, 1:]]
    body = body.loc[pd.to_datetime(body.date, errors='coerce').notna()]
    body.index = pd.PeriodIndex(pd.to_datetime(body.date), freq='M')
    return body[columns].apply(pd.to_numeric, errors='coerce')


def factors(raw):
    us = french(raw / 'ff5.zip').join(french(raw / 'mom.zip')).join(french(raw / 'st_rev.zip')) \
        .join(french(raw / 'lt_rev.zip'))
    dev = french(raw / 'dev5.zip').join(french(raw / 'dev_mom.zip'))
    tsmom = aqr(raw / 'tsmom.xlsx', 'TSMOM Factors', ['TSMOM', 'TSMOM^EQ', 'TSMOM^FI', 'TSMOM^FX', 'TSMOM^CM'])
    qmj = aqr(raw / 'qmj.xlsx', 'QMJ Factors', ['USA', 'Global'])
    bab = aqr(raw / 'bab.xlsx', 'BAB Factors', ['USA', 'Global'])
    named = {
        'US market over T-bill': us['Mkt-RF'], 'US size (SMB)': us.SMB, 'US value (HML)': us.HML,
        'US profitability (RMW)': us.RMW, 'US investment (CMA)': us.CMA, 'US momentum (UMD)': us.Mom,
        'US 1-month reversal': us.ST_Rev, 'US 3-5 year reversal': us.LT_Rev,
        'Developed ex-US value (HML)': dev.HML, 'Developed ex-US profitability (RMW)': dev.RMW,
        'Developed ex-US momentum (WML)': dev.WML,
        'Trend, all futures (TSMOM)': tsmom.TSMOM, 'Trend, equity index futures': tsmom['TSMOM^EQ'],
        'Trend, bond futures': tsmom['TSMOM^FI'], 'Trend, currencies': tsmom['TSMOM^FX'],
        'Trend, commodities': tsmom['TSMOM^CM'],
        'US quality (QMJ)': qmj.USA, 'Global quality (QMJ)': qmj.Global,
        'US low beta (BAB)': bab.USA, 'Global low beta (BAB)': bab.Global,
    }
    return pd.DataFrame(named)


def describe(x):
    x = x.dropna()
    wealth = (1 + x).cumprod()
    return {'months': len(x), 'mean': x.mean() * 12, 'volatility': x.std() * np.sqrt(12),
            'sharpe': x.mean() / x.std() * np.sqrt(12), 't': x.mean() / x.std() * np.sqrt(len(x)),
            'max_drawdown': float(1 - (wealth / wealth.cummax()).min())}


def by_period(frame):
    rows = []
    for name in frame:
        for period, (start, end) in PERIODS.items():
            x = frame[name].loc[start:end]
            if x.notna().sum() >= 24:
                rows.append({'factor': name, 'period': period, **describe(x),
                             'last': str(x.dropna().index[-1])})
    return pd.DataFrame(rows)


def anomalies(raw):
    """Chen-Zimmermann predictors: breadth by period and returns before and after publication."""
    returns = pd.read_parquet(raw / 'osap_returns.parquet')
    returns.index = pd.PeriodIndex(pd.to_datetime(returns.pop('date')), freq='M')
    returns = returns / 100
    docs = pd.read_csv(raw / 'osap_signals.csv').set_index('Acronym')
    breadth = []
    for period, (start, end) in PERIODS.items():
        window = returns.loc[start:end]
        stats = pd.DataFrame({c: describe(window[c]) for c in window if window[c].notna().sum() >= 24}).T
        breadth.append({'period': period, 'predictors': len(stats), 'median_mean': stats['mean'].median(),
                        'median_sharpe': stats.sharpe.median(), 'share_t_above_2': (stats.t > 1.96).mean(),
                        'share_t_above_3': (stats.t > 3).mean()})
    decay = []
    for signal in returns:
        if signal not in docs.index or pd.isna(docs.loc[signal, 'Year']):
            continue
        doc = docs.loc[signal]
        x = returns[signal]
        sample = x.loc[f"{int(doc.SampleStartYear)}-01":f"{int(doc.SampleEndYear)}-12"].dropna()
        after = x.loc[f"{int(doc.Year) + 1}-01":].dropna()
        if len(sample) >= 24 and len(after) >= 24:
            decay.append({'signal': signal, 'published': int(doc.Year), 'category': doc['Cat.Economic'],
                          'sample_mean': sample.mean() * 12, 'sample_t': describe(sample)['t'],
                          'after_mean': after.mean() * 12, 'after_t': describe(after)['t'],
                          'post2015_t': describe(x.loc['2015-01':])['t']})
    decay = pd.DataFrame(decay)
    summary = {
        'predictors': len(decay), 'last_month': str(returns.dropna(how='all').index[-1]),
        'median_sample_mean': decay.sample_mean.median(), 'median_after_mean': decay.after_mean.median(),
        'median_sample_t': decay.sample_t.median(), 'median_after_t': decay.after_t.median(),
        'share_sample_t_above_2': (decay.sample_t > 1.96).mean(),
        'share_after_t_above_2': (decay.after_t > 1.96).mean(),
        'share_lower_after': (decay.after_mean < decay.sample_mean).mean(),
    }
    categories = decay.groupby('category').agg(
        predictors=('signal', 'size'), share_t_above_2_since_2015=('post2015_t', lambda t: (t > 1.96).mean()),
        median_t_since_2015=('post2015_t', 'median')).sort_values('share_t_above_2_since_2015', ascending=False)
    return pd.DataFrame(breadth), decay, summary, categories


def figure(table, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    view = table.pivot(index='factor', columns='period', values='sharpe').reindex(table.factor.unique()[::-1])
    fig, ax = plt.subplots(figsize=(9, 7), dpi=150)
    rows = np.arange(len(view))
    for offset, period in zip((0.27, 0, -0.27), PERIODS):
        ax.barh(rows + offset, view[period], height=0.26, label=period)
    ax.set_yticks(rows, view.index, fontsize=8)
    ax.axvline(0, color='black', linewidth=0.8)
    ax.set_xlabel('Annualized Sharpe ratio of monthly returns, before costs')
    ax.legend(frameon=False, fontsize=8)
    ax.grid(axis='x', alpha=0.3)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--raw', type=Path, default=Path('data/indicator-review/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/indicator-review/run'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the source files first')
    args = parser.parse_args()
    if args.fetch:
        fetch(args.raw)
    args.output.mkdir(parents=True, exist_ok=True)
    table = by_period(factors(args.raw))
    breadth, decay, summary, categories = anomalies(args.raw)
    table.to_csv(args.output / 'factors.csv', index=False, float_format='%.6g')
    breadth.to_csv(args.output / 'anomaly_breadth.csv', index=False, float_format='%.6g')
    decay.to_csv(args.output / 'anomaly_decay.csv', index=False, float_format='%.6g')
    categories.to_csv(args.output / 'anomaly_categories.csv', float_format='%.6g')
    figure(table, args.output / 'sharpe_by_period.png')
    summary['inputs'] = {name: {'url': url, 'sha256': file_digest(args.raw / name)} for name, url in SOURCES.items()}
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2, default=float) + '\n')
    view = table.pivot(index='factor', columns='period', values='sharpe').reindex(table.factor.unique())
    print(view.to_string(float_format=lambda x: f'{x:.2f}'))
    print(breadth.to_string(float_format=lambda x: f'{x:.3f}'))
    print(json.dumps({k: v for k, v in summary.items() if k != 'inputs'}, indent=1, default=float))
    print(categories.to_string(float_format=lambda x: f'{x:.2f}'))


if __name__ == '__main__':
    main()
