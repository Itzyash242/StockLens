"""Technical indicators, risk metrics, correlation and backtesting."""
import numpy as np
import pandas as pd

TRADING_DAYS = 252


def sma(s, n): return s.rolling(n).mean()
def ema(s, n): return s.ewm(span=n, adjust=False).mean()


def rsi(s, n=14):
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def macd(s, fast=12, slow=26, signal=9):
    line = ema(s, fast) - ema(s, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def bollinger(s, n=20, k=2):
    mid = sma(s, n)
    sd = s.rolling(n).std()
    return mid + k * sd, mid, mid - k * sd


def max_drawdown(equity):
    return (equity / equity.cummax() - 1).min()


def risk_metrics(close, rf=0.0):
    r = close.pct_change().dropna()
    ann_ret = (close.iloc[-1] / close.iloc[0]) ** (TRADING_DAYS / len(r)) - 1
    vol = r.std() * np.sqrt(TRADING_DAYS)
    return {
        "Annual return": ann_ret,
        "Volatility": vol,
        "Sharpe ratio": (ann_ret - rf) / vol if vol else np.nan,
        "Max drawdown": max_drawdown(close),
        "VaR 95% (1-day)": np.percentile(r, 5),
        "Best day": r.max(),
        "Worst day": r.min(),
    }


def drawdown_series(close):
    return close / close.cummax() - 1


def backtest_sma(close, fast=20, slow=50, capital=100_000):
    """Long-only SMA crossover; signal acts on next day's open (no look-ahead)."""
    f, s = sma(close, fast), sma(close, slow)
    pos = (f > s).astype(int).shift(1).fillna(0)
    ret = close.pct_change().fillna(0)
    strat = capital * (1 + pos * ret).cumprod()
    hold = capital * (1 + ret).cumprod()
    cross = (f > s).astype(int).diff()
    trades = int((cross == 1).sum())
    return strat, hold, cross, trades, pos
