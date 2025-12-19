#!/usr/bin/env python3
"""
INSTITUTIONAL V5 - SINGLE POSITION FOCUS + STRICT DD CONTROL
=============================================================

KEY FIX: Instead of splitting capital across all coins,
trade only ONE position at a time with best signal quality.

This prevents correlated drawdown when multiple positions
hit stops simultaneously.

STRATEGY:
1. Filter to tradeable coins (vol > $10M, spread < 5bps)
2. Wait for strong trend + L2 confirmation
3. Trade ONE position at a time
4. Strict 3-5% portfolio drawdown limit
"""

import os
import sys
import time
import json
import warnings
import requests
import numpy as np
import pandas as pd
from typing import Dict, List, Tuple, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed

warnings.filterwarnings('ignore')

try:
    from numba import njit, prange
    NUMBA_AVAILABLE = True
except ImportError:
    NUMBA_AVAILABLE = False
    def njit(*args, **kwargs):
        def decorator(func):
            return func
        return decorator
    prange = range

try:
    from rich.console import Console
    from rich.table import Table
    from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn
    console = Console()
except ImportError:
    class FakeConsole:
        def print(self, *args, **kwargs): print(*args)
    console = FakeConsole()


# =====================================================================
# DATA FETCHER
# =====================================================================

class BitgetFetcher:
    BASE_URL = "https://api.bitget.com"

    def __init__(self):
        self.session = requests.Session()

    def get_tickers(self) -> List[Dict]:
        url = f"{self.BASE_URL}/api/v2/mix/market/tickers?productType=USDT-FUTURES"
        try:
            resp = self.session.get(url, timeout=30)
            data = resp.json()
            if data.get('code') == '00000':
                return data.get('data', [])
        except Exception:
            pass
        return []

    def fetch_ohlcv(self, symbol: str, limit: int = 500) -> Optional[pd.DataFrame]:
        url = f"{self.BASE_URL}/api/v2/mix/market/candles"
        params = {'symbol': symbol, 'productType': 'USDT-FUTURES', 'granularity': '15m', 'limit': str(limit)}
        try:
            resp = self.session.get(url, params=params, timeout=15)
            data = resp.json()
            if data.get('code') == '00000' and data.get('data'):
                df = pd.DataFrame(data['data'], columns=['ts', 'o', 'h', 'l', 'c', 'v', 'qv'])
                for c in ['o', 'h', 'l', 'c', 'v']: df[c] = pd.to_numeric(df[c], errors='coerce')
                df = df.sort_values('ts').reset_index(drop=True)
                return df
        except Exception:
            pass
        return None

    def fetch_orderbook(self, symbol: str) -> Dict:
        url = f"{self.BASE_URL}/api/v2/mix/market/merge-depth"
        params = {'symbol': symbol, 'productType': 'USDT-FUTURES', 'limit': '50'}
        try:
            resp = self.session.get(url, params=params, timeout=10)
            data = resp.json()
            if data.get('code') == '00000' and data.get('data'):
                ob = data['data']
                asks = [[float(x[0]), float(x[1])] for x in ob.get('asks', [])]
                bids = [[float(x[0]), float(x[1])] for x in ob.get('bids', [])]
                if asks and bids:
                    mid = (bids[0][0] + asks[0][0]) / 2
                    spread = (asks[0][0] - bids[0][0]) / mid * 10000
                    bid3 = sum(b[1] for b in bids[:3])
                    ask3 = sum(a[1] for a in asks[:3])
                    imbal = (bid3 - ask3) / (bid3 + ask3 + 1e-10)
                    return {'spread_bps': spread, 'imbalance': imbal}
        except Exception:
            pass
        return {}


# =====================================================================
# FEATURE CALCULATION
# =====================================================================

def calc_features(df: pd.DataFrame, imbal: float) -> pd.DataFrame:
    df = df.copy()
    df['ret'] = df['c'].pct_change()
    df['mom5'] = df['c'] / df['c'].shift(5) - 1
    df['mom10'] = df['c'] / df['c'].shift(10) - 1

    df['ema8'] = df['c'].ewm(span=8).mean()
    df['ema21'] = df['c'].ewm(span=21).mean()

    df['trend_up'] = ((df['c'] > df['ema8']) & (df['ema8'] > df['ema21'])).astype(float)
    df['trend_dn'] = ((df['c'] < df['ema8']) & (df['ema8'] < df['ema21'])).astype(float)

    # RSI
    delta = df['c'].diff()
    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    df['rsi'] = 100 - (100 / (1 + gain / (loss + 1e-10)))

    # ATR
    hl = df['h'] - df['l']
    hc = (df['h'] - df['c'].shift()).abs()
    lc = (df['l'] - df['c'].shift()).abs()
    df['atr'] = pd.concat([hl, hc, lc], axis=1).max(axis=1).rolling(14).mean()
    df['atr_pct'] = df['atr'] / df['c']

    # Signals
    df['long_sig'] = (
        df['trend_up'] * 0.4 +
        np.clip((50 - df['rsi']) / 100, 0, 0.3) +
        np.clip(df['mom10'] * 5, 0, 0.2) +
        (imbal > 0) * 0.1
    )

    df['short_sig'] = (
        df['trend_dn'] * 0.4 +
        np.clip((df['rsi'] - 50) / 100, 0, 0.3) +
        np.clip(-df['mom10'] * 5, 0, 0.2) +
        (imbal < 0) * 0.1
    )

    return df.dropna()


# =====================================================================
# NUMBA BACKTEST - SEQUENTIAL SINGLE POSITION
# =====================================================================

@njit(cache=True, fastmath=True)
def backtest_sequential(
    # All data concatenated with symbol boundaries
    prices: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    atr_pcts: np.ndarray,
    long_sigs: np.ndarray,
    short_sigs: np.ndarray,
    sym_starts: np.ndarray,
    sym_ends: np.ndarray,
    # Config
    sig_thr: float,
    atr_mult: float,
    tp_mult: float,
    leverage: int,
    risk_pct: float,
    max_dd: float,
    initial_bal: float = 10000.0
) -> Tuple[float, int, int, float, float]:
    """
    Sequential backtest - ONE position at a time.
    Scans all symbols at each time step, takes best signal.
    """

    n_symbols = len(sym_starts)
    balance = initial_bal
    peak = initial_bal
    max_dd_seen = 0.0
    wins = 0
    losses = 0

    # Find max candles (assume roughly equal)
    max_candles = 0
    for s in range(n_symbols):
        n = sym_ends[s] - sym_starts[s]
        if n > max_candles:
            max_candles = n

    # Iterate through time
    t = 50  # Warmup

    while t < max_candles - 15:
        # Find best signal across all symbols
        best_sig = 0.0
        best_sym = -1
        best_dir = 0
        best_idx = -1

        for s in range(n_symbols):
            start = sym_starts[s]
            end = sym_ends[s]
            idx = start + t

            if idx >= end - 15:
                continue

            # Check long
            if long_sigs[idx] > sig_thr and long_sigs[idx] > short_sigs[idx]:
                if long_sigs[idx] > best_sig:
                    best_sig = long_sigs[idx]
                    best_sym = s
                    best_dir = 1
                    best_idx = idx

            # Check short
            if short_sigs[idx] > sig_thr and short_sigs[idx] > long_sigs[idx]:
                if short_sigs[idx] > best_sig:
                    best_sig = short_sigs[idx]
                    best_sym = s
                    best_dir = -1
                    best_idx = idx

        # No signal this bar
        if best_sym < 0:
            t += 1
            continue

        # Entry
        entry = prices[best_idx]
        atr = atr_pcts[best_idx] * entry
        if atr < 0.0001 * entry:
            atr = 0.0001 * entry

        sl_dist = atr * atr_mult
        tp_dist = sl_dist * tp_mult

        if best_dir == 1:
            sl = entry - sl_dist
            tp = entry + tp_dist
        else:
            sl = entry + sl_dist
            tp = entry - tp_dist

        # Position size with strict risk
        risk = balance * risk_pct
        pos_size = risk / (sl_dist + 1e-10) * leverage

        # Simulate
        sym_start = sym_starts[best_sym]
        sym_end = sym_ends[best_sym]

        exit_p = 0.0
        bars_held = 0

        for j in range(best_idx + 1, min(best_idx + 15, sym_end)):
            bars_held += 1
            if best_dir == 1:
                if lows[j] <= sl:
                    exit_p = sl
                    break
                if highs[j] >= tp:
                    exit_p = tp
                    break
            else:
                if highs[j] >= sl:
                    exit_p = sl
                    break
                if lows[j] <= tp:
                    exit_p = tp
                    break

        if exit_p == 0.0:
            exit_p = prices[min(best_idx + 10, sym_end - 1)]

        # PnL
        if best_dir == 1:
            pnl = (exit_p - entry) * pos_size
        else:
            pnl = (entry - exit_p) * pos_size

        fees = pos_size * entry * 0.0012
        pnl -= fees

        balance += pnl

        if pnl > 0:
            wins += 1
        else:
            losses += 1

        # Drawdown check
        if balance > peak:
            peak = balance
        dd = (peak - balance) / peak if peak > 0 else 0
        if dd > max_dd_seen:
            max_dd_seen = dd

        # Stop if DD exceeded
        if dd > max_dd:
            break

        # Move time forward by bars held
        t += max(bars_held, 3)

    total = wins + losses
    if total == 0:
        return 0.0, 0, 0, 0.0, 0.0

    ret = (balance - initial_bal) / initial_bal * 100
    wr = wins / total
    pf = (wins * tp_mult) / (losses + 1) if losses > 0 else wins * tp_mult

    return ret, wins, losses, max_dd_seen, pf


@njit(cache=True, fastmath=True, parallel=True)
def batch_backtest_seq(
    prices: np.ndarray,
    highs: np.ndarray,
    lows: np.ndarray,
    atr_pcts: np.ndarray,
    long_sigs: np.ndarray,
    short_sigs: np.ndarray,
    sym_starts: np.ndarray,
    sym_ends: np.ndarray,
    configs: np.ndarray,
    initial_bal: float = 10000.0
) -> np.ndarray:
    """Parallel config sweep"""

    n_configs = configs.shape[0]
    results = np.zeros((n_configs, 5), dtype=np.float64)

    for i in prange(n_configs):
        c = configs[i]
        ret, wins, losses, dd, pf = backtest_sequential(
            prices, highs, lows, atr_pcts, long_sigs, short_sigs,
            sym_starts, sym_ends,
            c[0], c[1], c[2], int(c[3]), c[4], c[5],
            initial_bal
        )
        results[i, 0] = ret
        results[i, 1] = wins / (wins + losses + 1e-10)
        results[i, 2] = wins + losses
        results[i, 3] = dd
        results[i, 4] = pf

    return results


# =====================================================================
# CONFIG GENERATOR - YOUR 3-5% DD REQUIREMENT
# =====================================================================

def gen_configs(n: int) -> np.ndarray:
    c = np.zeros((n, 6), dtype=np.float64)
    c[:, 0] = np.random.uniform(0.30, 0.60, n)   # sig_thr
    c[:, 1] = np.random.uniform(1.5, 3.5, n)     # atr_mult
    c[:, 2] = np.random.uniform(2.0, 5.0, n)     # tp_mult
    c[:, 3] = np.random.randint(10, 35, n)       # leverage (lower for DD control)
    c[:, 4] = np.random.uniform(0.002, 0.006, n) # risk_pct (0.2-0.6% tighter)
    c[:, 5] = np.random.uniform(0.03, 0.05, n)   # max_dd (3-5% EXACT REQUIREMENT)
    return c


# =====================================================================
# MAIN
# =====================================================================

def main():
    NUM_CONFIGS = 400000

    console.print("\n[bold cyan]" + "=" * 70 + "[/bold cyan]")
    console.print("[bold cyan]  INSTITUTIONAL V5 - SINGLE POSITION + STRICT DD[/bold cyan]")
    console.print("[bold cyan]" + "=" * 70 + "[/bold cyan]")

    console.print(f"\nConfigs: [green]{NUM_CONFIGS:,}[/green]")
    console.print(f"Strategy: [yellow]Single position at a time (best signal)[/yellow]")
    console.print(f"DD Limit: [yellow]3-5% (your requirement)[/yellow]\n")

    start = time.time()
    fetcher = BitgetFetcher()

    # Get tickers
    console.print("[cyan]📥 Fetching symbols...[/cyan]")
    tickers = fetcher.get_tickers()
    console.print(f"[green]✓ {len(tickers)} symbols[/green]")

    # Filter by volume
    high_vol = [t for t in tickers if float(t.get('usdtVolume', 0)) > 10_000_000]
    symbols = [t['symbol'] for t in high_vol]
    console.print(f"[green]✓ {len(symbols)} high-volume (>$10M)[/green]")

    # Fetch orderbooks for spread filter
    console.print("[cyan]📥 Fetching orderbooks...[/cyan]")
    ob_data = {}
    with ThreadPoolExecutor(max_workers=20) as ex:
        futs = {ex.submit(fetcher.fetch_orderbook, s): s for s in symbols}
        for f in as_completed(futs):
            s = futs[f]
            try:
                ob = f.result()
                if ob and ob.get('spread_bps', 100) < 5:
                    ob_data[s] = ob
            except Exception:
                pass

    tradeable = list(ob_data.keys())
    console.print(f"[green]✓ {len(tradeable)} tradeable (spread <5bps)[/green]")

    # Fetch OHLCV
    console.print("[cyan]📥 Fetching OHLCV...[/cyan]")
    ohlcv = {}
    with ThreadPoolExecutor(max_workers=20) as ex:
        futs = {ex.submit(fetcher.fetch_ohlcv, s): s for s in tradeable}
        for f in as_completed(futs):
            s = futs[f]
            try:
                df = f.result()
                if df is not None and len(df) > 100:
                    ohlcv[s] = df
            except Exception:
                pass

    console.print(f"[green]✓ OHLCV for {len(ohlcv)} symbols[/green]")

    dl_time = time.time() - start
    console.print(f"[green]✓ Download: {dl_time:.1f}s[/green]")

    # Process features
    console.print("\n[yellow]⚡ Processing features...[/yellow]")
    processed = {}
    for sym, df in ohlcv.items():
        imbal = ob_data.get(sym, {}).get('imbalance', 0)
        try:
            feat = calc_features(df, imbal)
            if len(feat) > 60:
                processed[sym] = feat
        except Exception:
            pass

    console.print(f"[green]✓ Processed {len(processed)} symbols[/green]")

    # Build arrays
    console.print("\n[yellow]⚡ Building arrays...[/yellow]")

    all_p, all_h, all_l, all_atr, all_long, all_short = [], [], [], [], [], []
    sym_starts, sym_ends = [], []

    idx = 0
    for sym, df in processed.items():
        n = len(df)
        sym_starts.append(idx)
        sym_ends.append(idx + n)

        all_p.append(df['c'].values)
        all_h.append(df['h'].values)
        all_l.append(df['l'].values)
        all_atr.append(df['atr_pct'].values)
        all_long.append(df['long_sig'].values)
        all_short.append(df['short_sig'].values)

        idx += n

    all_p = np.concatenate(all_p).astype(np.float64)
    all_h = np.concatenate(all_h).astype(np.float64)
    all_l = np.concatenate(all_l).astype(np.float64)
    all_atr = np.concatenate(all_atr).astype(np.float64)
    all_long = np.concatenate(all_long).astype(np.float64)
    all_short = np.concatenate(all_short).astype(np.float64)
    sym_starts = np.array(sym_starts, dtype=np.int64)
    sym_ends = np.array(sym_ends, dtype=np.int64)

    console.print(f"[green]✓ {len(all_p):,} data points, {len(sym_starts)} symbols[/green]")

    # Generate configs
    console.print(f"\n[yellow]⚡ Generating {NUM_CONFIGS:,} configs...[/yellow]")
    configs = gen_configs(NUM_CONFIGS)

    # Warmup
    console.print("[yellow]⚡ JIT warmup...[/yellow]")
    _ = batch_backtest_seq(
        all_p[:1000], all_h[:1000], all_l[:1000], all_atr[:1000],
        all_long[:1000], all_short[:1000],
        np.array([0], dtype=np.int64), np.array([1000], dtype=np.int64),
        configs[:10], 10000.0
    )

    # Run
    console.print(f"[yellow]⚡ Running {NUM_CONFIGS:,} backtests...[/yellow]")

    bt_start = time.time()

    with Progress(TextColumn("{task.description}"), BarColumn(), console=console) as prog:
        task = prog.add_task("Backtesting...", total=100)
        results = batch_backtest_seq(
            all_p, all_h, all_l, all_atr, all_long, all_short,
            sym_starts, sym_ends, configs, 10000.0
        )
        prog.update(task, completed=100)

    bt_time = time.time() - bt_start
    total_time = time.time() - start

    console.print(f"\n[green]✓ {NUM_CONFIGS:,} in {bt_time:.1f}s ({NUM_CONFIGS/bt_time:,.0f}/sec)[/green]")
    console.print(f"[green]✓ Total: {total_time:.1f}s[/green]")

    # Analyze
    returns = results[:, 0]
    wrs = results[:, 1]
    trades = results[:, 2]
    dds = results[:, 3]
    pfs = results[:, 4]

    # Valid: profitable, >10 trades, DD < 5% (YOUR EXACT REQUIREMENT)
    valid = (returns > 0) & (trades >= 10) & (dds < 0.05)
    console.print(f"\n[cyan]Valid (profitable, >10 trades, <5% DD): {np.sum(valid):,}[/cyan]")

    # Sort by return
    sorted_idx = np.argsort(-returns)

    # Display top 20 VALID ONLY
    console.print("\n[bold cyan]" + "=" * 70 + "[/bold cyan]")
    console.print("[bold cyan]🏆 TOP 20 VALID CONFIGURATIONS (<5% DD)[/bold cyan]")
    console.print("[bold cyan]" + "=" * 70 + "[/bold cyan]\n")

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Rank")
    table.add_column("Return", justify="right")
    table.add_column("WR", justify="right")
    table.add_column("Trades", justify="right")
    table.add_column("DD", justify="right")
    table.add_column("PF", justify="right")
    table.add_column("Sig Thr", justify="right")

    count = 0
    for idx in sorted_idx:
        if trades[idx] < 10 or dds[idx] >= 0.05 or returns[idx] <= 0:
            continue  # Only show valid configs

        style = "green" if returns[idx] > 0 else "red"
        dd_style = "green" if dds[idx] < 0.05 else "red"

        table.add_row(
            str(count + 1),
            f"[{style}]{returns[idx]:.1f}%[/{style}]",
            f"{wrs[idx] * 100:.1f}%",
            str(int(trades[idx])),
            f"[{dd_style}]{dds[idx] * 100:.2f}%[/{dd_style}]",
            f"{pfs[idx]:.2f}",
            f"{configs[idx, 0]:.3f}"
        )

        count += 1
        if count >= 20:
            break

    console.print(table)

    # Best within DD limit
    best_idx = -1
    best_ret = -999
    for idx in sorted_idx:
        if dds[idx] < 0.05 and trades[idx] >= 10 and returns[idx] > best_ret:
            best_ret = returns[idx]
            best_idx = idx

    if best_idx >= 0:
        bc = configs[best_idx]
        console.print("\n[bold yellow]═══ BEST CONFIG (within 5% DD) ═══[/bold yellow]\n")
        console.print(f"Signal Threshold: {bc[0]:.3f}")
        console.print(f"ATR SL Mult: {bc[1]:.2f}")
        console.print(f"TP Mult: {bc[2]:.2f}x")
        console.print(f"Leverage: {int(bc[3])}x")
        console.print(f"Risk/Trade: {bc[4] * 100:.2f}%")
        console.print(f"Max DD Limit: {bc[5] * 100:.1f}%")

        console.print(f"\n[cyan]Performance:[/cyan]")
        console.print(f"  Return: [green]{returns[best_idx]:.1f}%[/green]")
        console.print(f"  Win Rate: {wrs[best_idx] * 100:.1f}%")
        console.print(f"  Trades: {int(trades[best_idx])}")
        console.print(f"  Max DD: [green]{dds[best_idx] * 100:.2f}%[/green]")
    else:
        console.print("\n[yellow]No config found within 5% DD limit with >10 trades[/yellow]")
        # Show best overall
        best_idx = sorted_idx[0]
        for idx in sorted_idx:
            if trades[idx] >= 3:
                best_idx = idx
                break
        bc = configs[best_idx]
        console.print(f"\n[cyan]Best Overall (DD={dds[best_idx]*100:.1f}%):[/cyan]")
        console.print(f"  Return: {returns[best_idx]:.1f}%")
        console.print(f"  Trades: {int(trades[best_idx])}")

    # Save
    output = {
        'date': time.strftime('%Y-%m-%d %H:%M:%S'),
        'configs': NUM_CONFIGS,
        'symbols': len(processed),
        'strategy': 'Single position, best signal, strict DD',
        'valid_count': int(np.sum(valid)),
        'best_config': {
            'sig_thr': float(configs[best_idx, 0]),
            'atr_mult': float(configs[best_idx, 1]),
            'tp_mult': float(configs[best_idx, 2]),
            'leverage': int(configs[best_idx, 3]),
            'risk_pct': float(configs[best_idx, 4]),
            'max_dd': float(configs[best_idx, 5])
        } if best_idx >= 0 else {},
        'best_results': {
            'return': float(returns[best_idx]),
            'win_rate': float(wrs[best_idx]),
            'trades': int(trades[best_idx]),
            'max_dd': float(dds[best_idx])
        } if best_idx >= 0 else {}
    }

    with open('institutional_v5_results.json', 'w') as f:
        json.dump(output, f, indent=2)

    console.print(f"\n[green]✓ Saved to institutional_v5_results.json[/green]")
    console.print("\n[bold green]🏦 V5 COMPLETE - STRICT DD CONTROL[/bold green]")


if __name__ == "__main__":
    main()
