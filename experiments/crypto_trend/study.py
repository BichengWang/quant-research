"""The 50-day trend rule on every liquid USDT coin (docs/crypto-trend-protocol.md).

Every pair filter, split, ranking, rule, cost, statistic and verdict is fixed by the protocol;
nothing here is tuned.

    python -m experiments.crypto_trend.study --fetch
    python -m experiments.crypto_trend.study --fetch-only
"""

import argparse
import csv
import hashlib
import io
import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.data import Panel, last_valid
from backtest.engine import Execution, run
from backtest.metrics import cagr, max_drawdown
from experiments.market_state.daily import file_digest
from experiments.new_strategies.study import holm
from experiments.sharpe_scan.study import fetch, raw_path

PROTOCOL = 'docs/crypto-trend-protocol.md'
S3 = 'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision'
HTTP = 'https://data.binance.vision'
PREFIX = 'data/spot/monthly/klines/'
FIRST_MONTH, LAST_MONTH = '2017-08', '2026-11'
END = pd.Timestamp('2026-11-30')
LOOKBACK = 50
VOLUME_DAYS = 30
TOP_N = 20
MIN_MEMBERS = 10
COST_BP = 20.0
BTC_COST_BP = 10.0
CAPITAL = 1_000_000.0
DAYS = 365
BOOT_REPS, BOOT_BLOCK, BOOT_SEED = 10_000, 30, 41
WORKERS = 16
EPOCH = date(1970, 1, 1)

TRACKERS = {'BTC', 'ETH', 'WBTC', 'BETH', 'WBETH', 'BNSOL'}
FIAT_GOLD = {'AEUR', 'AUD', 'BFUSD', 'BKRW', 'BUSD', 'DAI', 'EUR', 'EURI', 'FDUSD', 'FRAX', 'GBP', 'PAX',
             'PAXG', 'RLUSD', 'RWUSD', 'SUSD', 'TUSD', 'U', 'USD1', 'USDC', 'USDE', 'USDP', 'USDS',
             'USDSOLD', 'UST', 'USTC', 'XAUT', 'XUSD'}
LEVERAGED = {'BULL', 'BEAR'}
LEVERAGED_SUFFIXES = ('UP', 'DOWN', 'BULL', 'BEAR')
STOCK_EXCEPTIONS = {'AMB', 'ARB', 'BB', 'BNB', 'CKB', 'DGB', 'MOB', 'PHB', 'SHIB', 'TRB', 'VIB', 'YB'}
BOOKS = ('trend', 'hold', 'btc_trend')
CASES = ('normal', 'double_cost', 'late')


# ---------------------------------------------------------------- name filters

def base_symbol(pair):
    """The base coin of a USDT pair (e.g. LUNAUSDT -> LUNA)."""
    return pair[:-4] if pair.endswith('USDT') else pair


def exclusion_reason(base, listed_bases):
    """The protocol's first matching exclusion reason for a base symbol, else None."""
    if base in TRACKERS:
        return 'bitcoin_ether_tracker'
    if base in FIAT_GOLD:
        return 'stablecoin_fiat_gold'
    if base in LEVERAGED:
        return 'leveraged'
    for suffix in LEVERAGED_SUFFIXES:
        if base.endswith(suffix) and len(base) > len(suffix) and base[:-len(suffix)] in listed_bases:
            return 'leveraged'
    if base.endswith('B') and base not in STOCK_EXCEPTIONS:
        return 'tokenized_stock'
    return None


def filter_pairs(pairs):
    """Keep USDT pairs and count every excluded pair by the protocol's reason."""
    listed = sorted(p for p in pairs if p.endswith('USDT'))
    listed_bases = {base_symbol(p) for p in listed}
    kept, excluded = [], Counter()
    for pair in listed:
        reason = exclusion_reason(base_symbol(pair), listed_bases)
        if reason:
            excluded[reason] += 1
        else:
            kept.append(pair)
    return kept, dict(sorted(excluded.items()))


# ---------------------------------------------------------------- fetching

def _get(url, retries=5, timeout=180):
    error = None
    for attempt in range(retries):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'quant-research study'})
            return urllib.request.urlopen(request, timeout=timeout).read()
        except Exception as exc:  # network errors and transient status codes
            error = exc
            if attempt < retries - 1:
                time.sleep(min(8.0, 0.5 * 2 ** attempt))
    raise RuntimeError(f'{url}: {error}')


def _s3_xml(prefix, marker=''):
    params = {'delimiter': '/', 'prefix': prefix}
    if marker:
        params['marker'] = marker
    url = f'{S3}?{urllib.parse.urlencode(params, safe="/")}'
    return ET.fromstring(_get(url))


def list_pairs():
    """Every instrument prefix in the monthly kline archive."""
    ns = {'s': 'http://s3.amazonaws.com/doc/2006-03-01/'}
    pairs, marker = [], ''
    while True:
        root = _s3_xml(PREFIX, marker)
        for child in root.findall('s:CommonPrefixes', ns):
            pairs.append(child.findtext('s:Prefix', namespaces=ns).rstrip('/').rsplit('/', 1)[-1])
        if root.findtext('s:IsTruncated', namespaces=ns) != 'true':
            break
        marker = root.findtext('s:NextMarker', namespaces=ns)
        if not marker:
            marker = root.findall('s:CommonPrefixes', ns)[-1].findtext('s:Prefix', namespaces=ns)
    return sorted(pairs)


def list_pair_files(pair):
    """The pair's daily monthly kline zip keys from August 2017 through November 2026."""
    ns = {'s': 'http://s3.amazonaws.com/doc/2006-03-01/'}
    keys, marker = [], ''
    while True:
        root = _s3_xml(f'{PREFIX}{pair}/1d/', marker)
        for child in root.findall('s:Contents', ns):
            key = child.findtext('s:Key', namespaces=ns)
            if key.endswith('.zip'):
                month = key.rsplit('-1d-', 1)[-1].removesuffix('.zip')
                if FIRST_MONTH <= month <= LAST_MONTH:
                    keys.append(key)
        if root.findtext('s:IsTruncated', namespaces=ns) != 'true':
            break
        marker = root.findtext('s:NextMarker', namespaces=ns)
        if not marker:
            contents = root.findall('s:Contents', ns)
            marker = contents[-1].findtext('s:Key', namespaces=ns)
    return sorted(keys)


def _verified_zip(key, retries=5):
    url = f'{HTTP}/{urllib.parse.quote(key, safe="/")}'
    error = None
    for attempt in range(retries):
        try:
            payload = urllib.request.urlopen(
                urllib.request.Request(url, headers={'User-Agent': 'quant-research study'}), timeout=120).read()
            checksum = urllib.request.urlopen(
                urllib.request.Request(url + '.CHECKSUM', headers={'User-Agent': 'quant-research study'}),
                timeout=120).read().decode().split()[0].lower()
            if hashlib.sha256(payload).hexdigest() == checksum:
                return payload
            error = ValueError(f'{key}: SHA-256 differs from CHECKSUM')
        except Exception as exc:
            error = exc
        time.sleep(min(8.0, 0.5 * 2 ** attempt))
    raise RuntimeError(f'{key}: {error}')


def parse_klines(payload):
    """Daily rows (date, open, high, low, close, volume, quote_volume) from one monthly zip."""
    rows = []
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for name in archive.namelist():
            if not name.endswith('.csv'):
                continue
            with archive.open(name) as source:
                for line in io.TextIOWrapper(source, encoding='utf-8'):
                    fields = line.strip().split(',')
                    if not fields or fields == ['']:
                        continue
                    try:
                        stamp = int(fields[0])
                    except ValueError:
                        continue  # a header row
                    if len(fields) < 8:
                        continue
                    seconds = stamp // 1_000_000 if stamp >= 10 ** 14 else stamp // 1_000
                    day = (EPOCH + timedelta(days=seconds // 86_400)).isoformat()
                    o, h, lo, c, v = (float(x) for x in fields[1:6])
                    rows.append((day, o, h, lo, c, v, float(fields[7])))
    return rows


def _write_pair(raw, pair, rows):
    by_day = {row[0]: row for row in rows}
    ordered = [by_day[day] for day in sorted(by_day)]
    path = raw / f'{pair}.csv'
    tmp = path.with_name(path.name + '.tmp')
    with tmp.open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['date', 'open', 'high', 'low', 'close', 'volume', 'quote_volume'])
        for day, o, h, lo, c, v, q in ordered:
            writer.writerow([day, repr(o), repr(h), repr(lo), repr(c), repr(v), repr(q)])
    tmp.replace(path)
    return path


def _fetch_pair(raw, pair, manifest):
    name = f'{pair}.csv'
    path = raw / name
    if path.exists() and manifest.get(name) == file_digest(path):
        return name, manifest[name]
    keys = list_pair_files(pair)
    if not keys:
        return None, pair
    rows = []
    for key in keys:
        rows.extend(parse_klines(_verified_zip(key)))
    if not rows:
        return None, pair
    path = _write_pair(raw, pair, rows)
    return name, file_digest(path)


def _write_manifest(path, manifest):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(dict(sorted(manifest.items())), indent=2) + '\n')
    tmp.replace(path)


def fetch_raw(raw, workers=WORKERS):
    """Fetch and freeze every kept pair, BTCUSDT for btc_trend, ^IRX and the manifest."""
    raw.mkdir(parents=True, exist_ok=True)
    manifest_path = raw / 'manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    pairs = list_pairs()
    kept, excluded = filter_pairs(pairs)
    listed_usdt = sum(p.endswith('USDT') for p in pairs)
    need = sorted(set(kept) | {'BTCUSDT'})
    meta = {'kept': kept, 'fetch': need, 'excluded': excluded, 'listed_usdt': listed_usdt,
            'missing_daily': []}
    meta_path = raw / 'pairs.json'
    meta_path.write_text(json.dumps(meta, indent=2) + '\n')
    manifest['pairs.json'] = file_digest(meta_path)
    done, missing, errors = 0, [], []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(_fetch_pair, raw, pair, manifest) for pair in need]
        for future in as_completed(futures):
            try:
                name, result = future.result()
            except Exception as exc:
                errors.append(exc)
                continue
            if name is None:
                missing.append(result)
            else:
                manifest[name] = result
            _write_manifest(manifest_path, manifest)
            done += 1
            if done % 100 == 0 or done == len(futures):
                print(f'fetched {done}/{len(futures)} pairs', flush=True)
    irx_path = raw_path(raw, '^IRX')
    irx_name = irx_path.name
    if not (irx_path.exists() and manifest.get(irx_name) == file_digest(irx_path)):
        fetch('^IRX', start=date(2017, 1, 1), end=date(2026, 12, 4)).to_csv(irx_path, index=False)
    manifest[irx_name] = file_digest(irx_path)
    meta['fetch'] = [pair for pair in need if pair not in set(missing)]
    meta['missing_daily'] = sorted(missing)
    meta_path.write_text(json.dumps(meta, indent=2) + '\n')
    manifest['pairs.json'] = file_digest(meta_path)
    _write_manifest(manifest_path, manifest)
    if errors:
        raise RuntimeError(f'{len(errors)} pairs failed, e.g. {errors[0]}')
    return manifest


def verify_manifest(raw):
    path = raw / 'manifest.json'
    if not path.exists():
        raise FileNotFoundError(f'{path}: run with --fetch to freeze the Binance and ^IRX inputs')
    manifest = json.loads(path.read_text())
    for name, expected in manifest.items():
        file = raw / name
        if not file.exists():
            raise FileNotFoundError(f'{file}: missing input; run with --fetch')
        if file_digest(file) != expected:
            raise ValueError(f'{file}: SHA-256 differs from manifest.json')
    return manifest


def load_raw(raw):
    """Verify and load the frozen pieces, pair metadata, ^IRX closes and manifest."""
    manifest = verify_manifest(raw)
    meta = json.loads((raw / 'pairs.json').read_text())
    frames = {}
    for pair in meta['fetch']:
        frame = pd.read_csv(raw / f'{pair}.csv', parse_dates=['date'], index_col='date').sort_index()
        if frame.index.has_duplicates:
            raise ValueError(f'{pair}: duplicate dates')
        frames[pair] = frame
    irx = pd.read_csv(raw_path(raw, '^IRX'), parse_dates=['date'], index_col='date').close
    pieces = split_frames(frames)
    panel, volume = build_panel(pieces, end=END)
    return panel, volume, meta, irx, manifest, pieces


# ---------------------------------------------------------------- panels and pieces

def split_pair(pair, frame):
    """Split one pair at missing days into separate coins named PAIR#1, PAIR#2, ..."""
    frame = frame.sort_index()
    days = frame.index
    breaks = np.zeros(len(days), dtype=int)
    if len(days) > 1:
        breaks[1:] = (np.diff(days.values) > np.timedelta64(1, 'D')).astype(int)
        breaks = np.cumsum(breaks)
    pieces = {}
    for number, group in enumerate(frame.groupby(breaks), start=1):
        pieces[f'{pair}#{number}'] = group[1].copy()
    return pieces


def split_frames(frames):
    pieces = {}
    for pair in sorted(frames):
        pieces.update(split_pair(pair, frames[pair]))
    return dict(sorted(pieces.items()))


def build_panel(pieces, end=None):
    """Close-fill panel and quote-volume frame on a continuous daily UTC calendar."""
    start = min(frame.index.min() for frame in pieces.values())
    finish = end if end is not None else max(frame.index.max() for frame in pieces.values())
    dates = pd.date_range(start, finish, freq='D')
    columns = list(pieces)
    close = pd.DataFrame({name: pieces[name].close.reindex(dates) for name in columns}, index=dates)
    volume = pd.DataFrame({name: pieces[name].quote_volume.reindex(dates) for name in columns}, index=dates)
    open_ = close.shift(1).where(close.notna())
    dividend = pd.DataFrame(0.0, index=dates, columns=columns)
    panel = Panel(open_, close, close.copy(), dividend)
    return panel, volume


def month_end_dates(first_month=FIRST_MONTH, last=END):
    return pd.date_range(f'{first_month}-01', last, freq='ME')


def trend_signal(close):
    """1 where the close is above its 50-day mean including that day, else 0; NaN when history is short."""
    average = close.rolling(LOOKBACK, min_periods=LOOKBACK).mean()
    return (close > average).astype(float).where(average.notna() & close.notna())


def monthly_members(close, volume, month_ends, survivors=None):
    """Rank qualifying coins at each month-end by 30-day quoted volume; top 20 members."""
    present = close.notna()
    consecutive = present.rolling(LOOKBACK, min_periods=LOOKBACK).sum().eq(LOOKBACK)
    vol30 = volume.rolling(VOLUME_DAYS, min_periods=VOLUME_DAYS).sum()
    selections = {}
    for day in month_ends:
        if day not in close.index:
            continue
        eligible = close.loc[day].notna() & consecutive.loc[day] & vol30.loc[day].notna()
        if survivors is not None:
            eligible &= survivors.reindex(close.columns, fill_value=False).astype(bool)
        names = eligible[eligible].index
        ranked = sorted(((piece, float(vol30.at[day, piece])) for piece in names),
                        key=lambda item: (-item[1], item[0]))
        selections[day] = ranked[:TOP_N]
    return selections


def trend_decisions(panel, selections, first, end=None):
    """Target weights on days when the membership or any member's 50-day signal changes."""
    days = panel.days
    stop_day = pd.Timestamp(end) if end is not None else days[-1]
    start_i = int(days.searchsorted(pd.Timestamp(first)))
    stop_i = int(days.searchsorted(stop_day, side='right'))
    close = panel.close
    signal = trend_signal(close)
    sel_dates = sorted(selections)
    sel_index = pd.DatetimeIndex(sel_dates)
    positions = {symbol: j for j, symbol in enumerate(panel.symbols)}
    rows, dates = [], []
    previous_members = set()
    for i in range(start_i, stop_i):
        day = days[i]
        index = int(sel_index.searchsorted(day, side='right')) - 1
        if index < 0:
            continue
        members = [piece for piece, _ in selections[sel_dates[index]]]
        member_set = set(members)
        changed = (i == start_i) or (member_set != previous_members)
        if not changed and i > 0:
            earlier = days[i - 1]
            for piece in members:
                if pd.notna(close.at[day, piece]) and pd.notna(close.at[earlier, piece]):
                    a, b = signal.at[day, piece], signal.at[earlier, piece]
                    if pd.notna(a) and pd.notna(b) and (a > 0.5) != (b > 0.5):
                        changed = True
                        break
        if changed:
            row = np.zeros(len(panel.symbols))
            count = len(members)
            if count:
                for piece in members:
                    if pd.notna(close.at[day, piece]) and signal.at[day, piece] == 1.0:
                        row[positions[piece]] = 1.0 / count
            rows.append(row)
            dates.append(day)
        previous_members = member_set
    return pd.DataFrame(rows, index=pd.DatetimeIndex(dates), columns=panel.symbols, dtype=float)


def hold_decisions(panel, selections):
    """Equal-weight members, re-sized at every month-end close."""
    positions = {symbol: j for j, symbol in enumerate(panel.symbols)}
    rows, dates = [], []
    for day in sorted(selections):
        if day < panel.days[0] or day > panel.days[-1]:
            continue
        members = [piece for piece, _ in selections[day]]
        row = np.zeros(len(panel.symbols))
        if members:
            for piece in members:
                row[positions[piece]] = 1.0 / len(members)
        rows.append(row)
        dates.append(day)
    return pd.DataFrame(rows, index=pd.DatetimeIndex(dates), columns=panel.symbols, dtype=float)


def btc_decisions(close, first, end=None):
    """Fully invested on one coin when held; decision rows only when the signal changes."""
    signal = trend_signal(close.to_frame()).iloc[:, 0]
    stop = pd.Timestamp(end) if end is not None else close.index[-1]
    days = close.index[(close.index >= pd.Timestamp(first)) & (close.index <= stop)]
    rows, dates = [], []
    previous = None
    for day in days:
        value = signal.at[day]
        held = bool(pd.notna(value) and value > 0.5)
        if previous is None or held != previous:
            rows.append([1.0 if held else 0.0])
            dates.append(day)
            previous = held
    return pd.DataFrame(rows, index=pd.DatetimeIndex(dates), columns=[close.name], dtype=float)


def shift_decisions(weights, panel):
    """Move every decision row one day later, dropping rows past the panel's last day."""
    return weights.reindex(panel.days).shift(1).dropna(how='all')


# ---------------------------------------------------------------- books and returns

def excess_returns(result, panel, rf):
    """Daily return over the T-bill with idle cash earning it.

    The engine trades at session t's open, which equals the previous close because the panel's
    open is the previous close, so result.cash at t is cash after trading at the previous close.
    The invested share at that previous close after trading is therefore
    1 - cash / (cash + shares[t] * open[t]); the T-bill is credited only on the cash share.
    """
    index = result.returns.index
    previous = (result.shares * panel.open.reindex(index)).fillna(0.0).sum(axis=1)
    equity_before = result.cash + previous
    invested = 1.0 - result.cash / equity_before
    return (result.returns - invested * rf.reindex(index)).rename('excess')


def execution(book, case):
    rate = BTC_COST_BP if book == 'btc_trend' else COST_BP
    if case == 'double_cost':
        rate *= 2.0
    return Execution(capital=CAPITAL, fee=0.0, slippage=0.0, fee_bps=rate, fractional=True)


def run_case(panel, weights, rf, book, case, first):
    decisions = weights if case != 'late' else shift_decisions(weights, panel)
    start = pd.Timestamp(first) + pd.Timedelta(1, 'D')
    result = run(panel, decisions, execution(book, case), start=start, end=END)
    return result, excess_returns(result, panel, rf)


def annual_sharpe(values):
    x = np.asarray(values, float)
    if len(x) < 2:
        return float('nan')
    spread = x.std(ddof=1)
    return float(x.mean() / spread * np.sqrt(DAYS)) if spread > 0 else float('nan')


def annual_alpha(y, x):
    """365 times the intercept of an ordinary least-squares fit of y on x."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    if len(x) < 2:
        return float('nan')
    xm, ym = x.mean(), y.mean()
    variance = ((x - xm) ** 2).sum()
    if variance == 0:
        return float('nan')
    beta = ((x - xm) * (y - ym)).sum() / variance
    return float(DAYS * (ym - beta * xm))


def t_bill_return(irx, days):
    """(^IRX close on or before each day) / 100 / 365."""
    values = irx.reindex(days, method='ffill') / 100 / DAYS
    if values.isna().any():
        raise ValueError(f'no ^IRX close on or before {values[values.isna()].index[0].date()}')
    return values


def describe_book(book, case, result, excess, rf):
    total = excess + rf.reindex(excess.index)
    wealth = CAPITAL * (1 + total).cumprod()
    return {
        'book': book, 'case': case,
        'start': excess.index[0].date().isoformat(), 'end': excess.index[-1].date().isoformat(),
        'days': len(excess),
        'cagr': cagr(float(wealth.iloc[-1] / CAPITAL - 1), excess.index[0], excess.index[-1]),
        'volatility': float(total.std(ddof=1) * np.sqrt(DAYS)),
        'max_drawdown': max_drawdown(wealth.to_numpy(), CAPITAL),
        'sharpe': annual_sharpe(excess), 'exposure': float(result.weights.abs().sum(axis=1).mean()),
        'turnover': float(result.turnover.mean() * DAYS),
    }


# ---------------------------------------------------------------- bootstrap and tests

def _sharpe_draws(sample):
    mean = sample.mean(axis=1)
    spread = sample.std(axis=1, ddof=1)
    with np.errstate(invalid='ignore', divide='ignore'):
        return np.where(spread > 0, mean / spread * np.sqrt(DAYS), np.nan)


def _alpha_draws(y, x):
    xm, ym = x.mean(axis=1), y.mean(axis=1)
    xc = x - xm[:, None]
    variance = (xc * xc).sum(axis=1)
    beta = ((xc * (y - ym[:, None])).sum(axis=1)) / variance
    return DAYS * (ym - beta * xm)


def bootstrap_tests(trend, hold, btc, reps=BOOT_REPS, block=BOOT_BLOCK, seed=BOOT_SEED, chunk=250):
    """Paired circular block-bootstrap intervals and one-sided p-values for H1, H2 and H3."""
    t = np.asarray(trend, float)
    h = np.asarray(hold, float)
    b = np.asarray(btc, float)
    n = len(t)
    observed = {
        'H1': annual_sharpe(t),
        'H2': annual_sharpe(t) - annual_sharpe(h),
        'H3': annual_alpha(t, b),
    }
    draws = {name: np.empty(reps) for name in observed}
    rng = np.random.default_rng(seed)
    blocks = -(-n // block)
    done = 0
    while done < reps:
        size = min(chunk, reps - done)
        starts = rng.integers(0, n, size=(size, blocks))
        index = (starts[:, :, None] + np.arange(block)).reshape(size, -1)[:, :n] % n
        sample_t, sample_h, sample_b = t[index], h[index], b[index]
        st, sh = _sharpe_draws(sample_t), _sharpe_draws(sample_h)
        draws['H1'][done:done + size] = st
        draws['H2'][done:done + size] = st - sh
        draws['H3'][done:done + size] = _alpha_draws(sample_t, sample_b)
        done += size
    out = {}
    for name, statistic in observed.items():
        values = draws[name]
        low, high = np.percentile(values, [2.5, 97.5])
        out[name] = {
            'statistic': float(statistic),
            'p_value': float(np.mean(values <= 0.0)),
            'interval_95': [float(low), float(high)],
            'draws': reps, 'block': block, 'seed': seed,
        }
    return out


def verdicts(tests, robustness):
    generalized = (tests['H1']['holm_p'] < 0.05 and tests['H2']['holm_p'] < 0.05
                   and all(robustness[case]['H1'] > 0 and robustness[case]['H2'] > 0
                           for case in ('double_cost', 'late')))
    worth = (tests['H3']['holm_p'] < 0.05
             and all(robustness[case]['H3'] > 0 for case in ('double_cost', 'late')))
    return {'rule_generalizes': bool(generalized), 'worth_adding': bool(worth)}


# ---------------------------------------------------------------- descriptive

def coins_table(panel, rf, selections):
    """Coin-by-coin before-cost rule and holding Sharpe over each coin's member days."""
    close = panel.close
    signal = trend_signal(close)
    member_days = defaultdict(list)
    dates = sorted(selections)
    for k, day in enumerate(dates[:-1]):
        following = dates[k + 1]
        window = panel.days[(panel.days > day) & (panel.days <= following)]
        for piece, _ in selections[day]:
            member_days[piece].extend(window)
    rows = []
    for piece in sorted(member_days):
        days = pd.DatetimeIndex(sorted(set(member_days[piece])))
        series = close[piece]
        rule, hold = [], []
        held = 0
        for day in days:
            previous_day = day - pd.Timedelta(1, 'D')
            if previous_day in series.index and pd.notna(series.at[day]) and pd.notna(series.at[previous_day]):
                coin_excess = series.at[day] / series.at[previous_day] - 1 - rf.at[day]
            else:
                coin_excess = 0.0
            sig = signal.at[previous_day, piece] if previous_day in signal.index else np.nan
            is_held = bool(pd.notna(sig) and sig > 0.5 and pd.notna(series.at[day])
                           and pd.notna(series.at[previous_day]))
            if is_held:
                held += 1
            rule.append(coin_excess if is_held else 0.0)
            hold.append(coin_excess if pd.notna(series.at[day]) and pd.notna(series.at[previous_day]) else 0.0)
        # A coin the rule never held earned exactly the T-bill: a Sharpe of zero, not an unknown one.
        rule_sharpe, hold_sharpe = annual_sharpe(rule) if held else 0.0, annual_sharpe(hold)
        rows.append({
            'piece': piece, 'symbol': piece.split('#')[0],
            'first_member': days[0].date().isoformat(), 'last_member': days[-1].date().isoformat(),
            'member_days': len(days), 'held_days': held,
            'sharpe_rule': rule_sharpe, 'sharpe_hold': hold_sharpe,
            'rule_above_zero': bool(np.isfinite(rule_sharpe) and rule_sharpe > 0),
            'rule_beats_hold': bool(np.isfinite(rule_sharpe) and np.isfinite(hold_sharpe)
                                    and rule_sharpe > hold_sharpe),
            'survived': bool(pd.notna(close.at[END, piece])),
        })
    return pd.DataFrame(rows)


def coin_summary(coins):
    out = {}
    for label, flag in (('still_trading', True), ('series_ended', False)):
        group = coins.loc[coins.survived == flag]
        total = len(group)
        out[label] = {
            'coins': total,
            'rule_sharpe_above_zero': float(group.rule_above_zero.mean()) if total else None,
            'rule_beats_hold': float(group.rule_beats_hold.mean()) if total else None,
        }
    return out


def halt_loss(result, panel):
    """Annual return lost if positions sold after a member's last close had been worth zero."""
    trades = result.trades
    if trades.empty:
        return {'exits': 0, 'fraction': 0.0, 'annual_return_lost': 0.0}
    last = pd.Series(panel.days[np.maximum(last_valid(panel.close), 0)], index=panel.symbols)
    last_dates = last.reindex(trades.symbol).to_numpy()
    gone = trades.loc[(trades.shares < 0) & (trades.day.to_numpy() > last_dates)]
    if gone.empty:
        return {'exits': 0, 'fraction': 0.0, 'annual_return_lost': 0.0}
    value = (gone.shares.abs() * gone.price).to_numpy()
    equity = result.equity.shift(1).reindex(gone.day).to_numpy()
    fraction = float(np.nansum(value / equity))
    years = len(result.returns) / DAYS
    return {'exits': len(gone), 'fraction': fraction,
            'annual_return_lost': float(fraction / years) if years else None}


def figure(dailies, path):
    import matplotlib
    import matplotlib.dates
    import matplotlib.ticker
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 4.5))
    colors = {'trend': 'tab:blue', 'hold': 'tab:red', 'btc_trend': 'black'}
    labels = {'trend': 'Trend on liquid coins', 'hold': 'Hold all members', 'btc_trend': 'Bitcoin trend'}
    for book in BOOKS:
        series = dailies[(book, 'normal')]
        curve = (1 + series).cumprod()
        ax.plot(curve.index, curve, color=colors[book], lw=1.2, label=labels[book])
    ax.set_yscale('log')
    ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'\\${v:g}'))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_title('Growth of $1 over T-bills after costs, 50-day trend rule', fontsize=11)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- raw verification

def verify_raw(raw):
    """Report raw archive coverage and anomalies without running any book."""
    panel, volume, meta, irx, manifest, pieces = load_raw(raw)
    kept = set(meta['kept'])
    universe_cols = [piece for piece in panel.symbols if piece.split('#')[0] in kept]
    universe = panel.select(universe_cols)
    universe_volume = volume[universe_cols]
    frames = {}
    for pair in meta['fetch']:
        frames[pair] = pd.read_csv(raw / f'{pair}.csv', parse_dates=['date'], index_col='date')
    gaps, gap_lengths, gapped_pairs, missing_days = 0, Counter(), [], 0
    for pair, frame in frames.items():
        diff = np.diff(frame.index.values)
        if len(diff) == 0:
            continue
        large = diff > np.timedelta64(1, 'D')
        if large.any():
            gapped_pairs.append(pair)
            gaps += int(large.sum())
            for value in diff[large]:
                days = int(value / np.timedelta64(1, 'D'))
                gap_lengths[str(days)] += 1
                missing_days += days - 1
    months = month_end_dates()
    selections = monthly_members(universe.close, universe_volume, months)
    first = next((day for day in months if len(selections[day]) >= MIN_MEMBERS), None)
    if first is None:
        raise ValueError('no month-end has at least 10 members')
    test_dates = [day for day in months if day >= first]
    member_mask = pd.DataFrame(False, index=universe.days, columns=universe.symbols)
    for k, day in enumerate(test_dates[:-1]):
        following = test_dates[k + 1]
        window = universe.days[(universe.days > day) & (universe.days <= following)]
        for piece, _ in selections[day]:
            member_mask.loc[window, piece] = True
    returns = universe.close.pct_change(fill_method=None)
    extreme = (returns.abs() > 0.9) & member_mask
    extreme_counts = extreme.sum(axis=0)
    extreme_symbols = {piece: int(extreme_counts[piece]) for piece in extreme_counts.index
                       if extreme_counts[piece] > 0}
    return {
        'pairs_kept': len(meta['kept']), 'pairs_fetched': len(meta['fetch']),
        'missing_daily': meta.get('missing_daily', []),
        'listed_usdt': meta['listed_usdt'], 'excluded': meta['excluded'],
        'pieces': len(pieces), 'universe_pieces': len(universe_cols),
        'gap_count': gaps, 'gapped_pairs': len(gapped_pairs),
        'missing_days': missing_days, 'gap_length_days': dict(sorted(gap_lengths.items(), key=lambda kv: int(kv[0]))),
        'first_membership_month': first.strftime('%Y-%m'),
        'last_membership_month': test_dates[-1].strftime('%Y-%m'),
        'months_from_first': len(test_dates),
        'first_month_members': [piece for piece, _ in selections[test_dates[0]]],
        'last_month_members': [piece for piece, _ in selections[test_dates[-1]]],
        'extreme_member_returns': int(extreme.to_numpy().sum()),
        'extreme_return_symbols': extreme_symbols,
        'manifest_files': len(manifest),
    }


# ---------------------------------------------------------------- run

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--raw', type=Path, default=Path('data/crypto-trend/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/crypto-trend'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Binance klines and ^IRX first')
    parser.add_argument('--fetch-only', action='store_true', help='fetch the inputs, verify them and stop')
    args = parser.parse_args()
    if args.fetch_only:
        args.fetch = True
    if not args.fetch_only and (args.output / 'summary.json').exists():
        raise FileExistsError(f'{args.output / "summary.json"}: the study already ran; it runs once')
    if args.fetch:
        fetch_raw(args.raw)
    if args.fetch_only:
        print(json.dumps(verify_raw(args.raw), indent=1, default=float))
        return

    panel, volume, meta, irx, manifest, pieces = load_raw(args.raw)
    if END not in panel.days:
        raise ValueError(f'the archive ends on {panel.days[-1].date()}, not {END.date()}')
    kept = set(meta['kept'])
    universe_cols = [piece for piece in panel.symbols if piece.split('#')[0] in kept]
    universe = panel.select(universe_cols)
    universe_volume = volume[universe_cols]
    rf = t_bill_return(irx, panel.days)
    months = month_end_dates()
    all_members = monthly_members(universe.close, universe_volume, months)
    first = next((day for day in months if len(all_members[day]) >= MIN_MEMBERS), None)
    if first is None:
        raise ValueError('no month-end has at least 10 members')
    test_dates = [day for day in months if day >= first]
    selections = {day: all_members[day] for day in test_dates}
    btc_cols = [piece for piece in panel.symbols if piece.split('#')[0] == 'BTCUSDT']
    btc_col = next((piece for piece in btc_cols
                    if panel.close.at[first, piece] == panel.close.at[first, piece]), None)
    if btc_col is None:
        raise ValueError('BTCUSDT has no bar at the first membership close')

    trend_w = trend_decisions(universe, selections, first, end=END)
    hold_w = hold_decisions(universe, selections)
    btc_panel = panel.select([btc_col])
    btc_w = btc_decisions(panel.close[btc_col], first, end=END)

    dailies, results, rows = {}, {}, []
    for book in BOOKS:
        book_panel = btc_panel if book == 'btc_trend' else universe
        weights = {'trend': trend_w, 'hold': hold_w, 'btc_trend': btc_w}[book]
        for case in CASES:
            result, excess = run_case(book_panel, weights, rf, book, case, first)
            results[(book, case)] = result
            dailies[(book, case)] = excess
            rows.append(describe_book(book, case, result, excess, rf))
    metrics = pd.DataFrame(rows)

    yearly_rows = []
    for book in BOOKS:
        excess = dailies[(book, 'normal')]
        for year, group in excess.groupby(excess.index.year):
            yearly_rows.append({'book': book, 'year': int(year), 'days': len(group),
                                'sharpe': annual_sharpe(group),
                                'excess_return': float((1 + group).prod() - 1)})
    yearly = pd.DataFrame(yearly_rows)

    tests = bootstrap_tests(dailies[('trend', 'normal')], dailies[('hold', 'normal')],
                            dailies[('btc_trend', 'normal')])
    adjusted = holm({name: value['p_value'] for name, value in tests.items()})
    for name, value in tests.items():
        value['holm_p'] = adjusted[name]
    robustness = {}
    for case in ('double_cost', 'late'):
        t, h, b = (dailies[('trend', case)], dailies[('hold', case)], dailies[('btc_trend', case)])
        robustness[case] = {'H1': annual_sharpe(t), 'H2': annual_sharpe(t) - annual_sharpe(h),
                            'H3': annual_alpha(t, b)}

    member_rows = []
    for day in test_dates:
        for rank, (piece, volume_sum) in enumerate(selections[day], start=1):
            member_rows.append({'month': day.strftime('%Y-%m'), 'rank': rank, 'piece': piece,
                                'volume': volume_sum})
    members = pd.DataFrame(member_rows)

    coins = coins_table(universe, rf, selections)
    halted = halt_loss(results[('trend', 'normal')], universe)

    survivors = universe.close.loc[END].notna()
    survivor_members = monthly_members(universe.close, universe_volume, months, survivors=survivors)
    survivor_selections = {day: survivor_members[day] for day in test_dates}
    survivor_trend = trend_decisions(universe, survivor_selections, first, end=END)
    survivor_hold = hold_decisions(universe, survivor_selections)
    survivor_rows = []
    for book in BOOKS:
        book_panel = btc_panel if book == 'btc_trend' else universe
        weights = {'trend': survivor_trend, 'hold': survivor_hold, 'btc_trend': btc_w}[book]
        for case in CASES:
            result, excess = run_case(book_panel, weights, rf, book, case, first)
            survivor_rows.append(describe_book(book, case, result, excess, rf))
    survivorship = pd.DataFrame(survivor_rows)

    args.output.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(args.output / 'metrics.csv', index=False, float_format='%.10g')
    yearly.to_csv(args.output / 'yearly.csv', index=False, float_format='%.10g')
    coins.to_csv(args.output / 'coins.csv', index=False, float_format='%.10g')
    members.to_csv(args.output / 'members.csv', index=False, float_format='%.10g')
    survivorship.to_csv(args.output / 'survivorship.csv', index=False, float_format='%.10g')
    daily = pd.DataFrame({book if case == 'normal' else f'{book}_{case}': dailies[(book, case)]
                          for book in BOOKS for case in CASES})
    daily.rename_axis('date').to_csv(args.output / 'daily.csv', float_format='%.10g')
    figure(dailies, args.output / 'trend.png')

    summary = {
        'protocol': PROTOCOL,
        'inputs_hash': hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
        'inputs': manifest,
        'settings': {'capital': CAPITAL, 'cost_bp': COST_BP, 'btc_cost_bp': BTC_COST_BP,
                     'lookback': LOOKBACK, 'volume_days': VOLUME_DAYS, 'top_n': TOP_N,
                     'min_members': MIN_MEMBERS, 'bootstrap_reps': BOOT_REPS,
                     'bootstrap_block': BOOT_BLOCK, 'bootstrap_seed': BOOT_SEED},
        'counts': {'pairs_kept': len(meta['kept']), 'pairs_fetched': len(meta['fetch']),
                   'missing_daily': meta.get('missing_daily', []),
                   'listed_usdt': meta['listed_usdt'], 'pairs_excluded': meta['excluded'],
                   'pieces': len(pieces), 'universe_pieces': len(universe_cols),
                   'first_membership': first.date().isoformat(),
                   'first_member_month': first.strftime('%Y-%m'),
                   'last_member_month': test_dates[-1].strftime('%Y-%m'),
                   'months_from_first': len(test_dates)},
        'tests': tests,
        'holm': adjusted,
        'robustness': robustness,
        'verdicts': verdicts(tests, robustness),
        'halt_loss': halted,
        'coins': coin_summary(coins),
    }
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2, default=float) + '\n')
    view = metrics.loc[metrics.case == 'normal', ['book', 'sharpe', 'cagr', 'volatility', 'max_drawdown',
                                                  'exposure', 'turnover']]
    print(view.to_string(index=False, float_format=lambda x: f'{x:,.3f}'))
    print(json.dumps({'tests': {k: {'statistic': v['statistic'], 'p_value': v['p_value'],
                                    'holm_p': v['holm_p']} for k, v in tests.items()},
                      'verdicts': summary['verdicts']}, indent=1))


if __name__ == '__main__':
    main()
