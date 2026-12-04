"""SQL layer (SQLite): schema, ingestion (Yahoo Finance or demo data), queries."""
import sqlite3
from pathlib import Path
import numpy as np
import pandas as pd

DB_PATH = Path(__file__).parent / "stocks.db"

WATCHLIST = {
    "RELIANCE.NS": ("Reliance Industries", "Energy"),
    "TCS.NS": ("Tata Consultancy Services", "IT"),
    "INFY.NS": ("Infosys", "IT"),
    "HDFCBANK.NS": ("HDFC Bank", "Banking"),
    "ITC.NS": ("ITC Ltd", "FMCG"),
    "AAPL": ("Apple Inc.", "Technology"),
    "MSFT": ("Microsoft Corp.", "Technology"),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS stocks(
    symbol TEXT PRIMARY KEY, name TEXT, sector TEXT);
CREATE TABLE IF NOT EXISTS prices(
    symbol TEXT NOT NULL, date TEXT NOT NULL,
    open REAL, high REAL, low REAL, close REAL, volume INTEGER,
    PRIMARY KEY(symbol, date),
    FOREIGN KEY(symbol) REFERENCES stocks(symbol));
CREATE INDEX IF NOT EXISTS idx_prices_date ON prices(date);
CREATE VIEW IF NOT EXISTS v_daily_returns AS
SELECT symbol, date, close,
       close / LAG(close) OVER (PARTITION BY symbol ORDER BY date) - 1 AS ret
FROM prices;
"""

PRESET_QUERIES = {
    "Latest close per stock": """SELECT s.symbol, s.name, s.sector, p.date, ROUND(p.close,2) AS close
FROM stocks s JOIN prices p ON p.symbol=s.symbol
WHERE p.date=(SELECT MAX(date) FROM prices WHERE symbol=s.symbol)""",
    "Average volume by sector": """SELECT s.sector, ROUND(AVG(p.volume)) AS avg_volume, COUNT(DISTINCT s.symbol) AS stocks
FROM prices p JOIN stocks s ON s.symbol=p.symbol GROUP BY s.sector ORDER BY avg_volume DESC""",
    "Top 10 best days (all stocks)": """SELECT symbol, date, ROUND(ret*100,2) AS return_pct
FROM v_daily_returns WHERE ret IS NOT NULL ORDER BY ret DESC LIMIT 10""",
    "Most volatile stocks": """SELECT symbol, ROUND(AVG(ret*ret)*10000,4) AS var_proxy, COUNT(*) AS days
FROM v_daily_returns WHERE ret IS NOT NULL GROUP BY symbol ORDER BY var_proxy DESC""",
}

TOP_MOVERS_SQL = """
WITH last AS (SELECT symbol, MAX(date) d FROM prices GROUP BY symbol),
cur AS (SELECT p.symbol, p.close, l.d FROM prices p JOIN last l ON p.symbol=l.symbol AND p.date=l.d),
prev AS (SELECT p.symbol, p.close FROM prices p JOIN last l ON p.symbol=l.symbol
         WHERE p.date=(SELECT MAX(date) FROM prices WHERE symbol=p.symbol AND date<l.d))
SELECT c.symbol AS symbol, s.name AS name, ROUND(c.close,2) AS close,
       ROUND((c.close/pv.close-1)*100,2) AS change_pct
FROM cur c JOIN prev pv ON pv.symbol=c.symbol JOIN stocks s ON s.symbol=c.symbol
ORDER BY change_pct DESC"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn


def row_count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM prices").fetchone()[0]


def fetch_live(symbol: str, period: str = "2y") -> pd.DataFrame:
    import yfinance as yf
    df = yf.download(symbol, period=period, auto_adjust=True, progress=False)
    if df.empty:
        raise ValueError(f"No data returned for {symbol}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.rename(columns=str.lower)[["open", "high", "low", "close", "volume"]].dropna()
    df.index = pd.to_datetime(df.index).strftime("%Y-%m-%d")
    return df


def generate_demo(symbol: str, days: int = 750) -> pd.DataFrame:
    """Realistic geometric-Brownian-motion series (offline fallback)."""
    rng = np.random.default_rng(sum(map(ord, symbol)))
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    rets = rng.normal(0.0005, 0.016, days)
    close = rng.uniform(150, 3000) * np.exp(np.cumsum(rets))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.004, days))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, days)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, days)))
    vol = rng.lognormal(15, 0.35, days).astype(int)
    df = pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": vol}, index=idx)
    df.index = df.index.strftime("%Y-%m-%d")
    return df


def save_prices(conn, symbol, df, name=None, sector=None):
    conn.execute("INSERT OR IGNORE INTO stocks VALUES (?,?,?)", (symbol, name or symbol, sector or "Other"))
    rows = [(symbol, d, r.open, r.high, r.low, r.close, int(r.volume)) for d, r in df.iterrows()]
    conn.executemany("INSERT OR REPLACE INTO prices VALUES (?,?,?,?,?,?,?)", rows)
    conn.commit()


def load_all(conn, source="demo", period="2y", symbols=None):
    errors = []
    for sym in (symbols or WATCHLIST):
        name, sector = WATCHLIST.get(sym, (sym, "Other"))
        try:
            df = fetch_live(sym, period) if source == "live" else generate_demo(sym)
            save_prices(conn, sym, df, name, sector)
        except Exception as e:  # network/ticker problems shouldn't crash the app
            errors.append(f"{sym}: {e}")
    return errors


def symbols(conn) -> list:
    return [r[0] for r in conn.execute("SELECT symbol FROM stocks ORDER BY symbol")]


def get_prices(conn, symbol) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT date,open,high,low,close,volume FROM prices WHERE symbol=? ORDER BY date",
        conn, params=[symbol], parse_dates=["date"]).set_index("date")


def get_close_matrix(conn, syms) -> pd.DataFrame:
    q = f"SELECT symbol,date,close FROM prices WHERE symbol IN ({','.join('?'*len(syms))})"
    df = pd.read_sql_query(q, conn, params=list(syms), parse_dates=["date"])
    return df.pivot(index="date", columns="symbol", values="close").sort_index().ffill().dropna()


def top_movers(conn) -> pd.DataFrame:
    return pd.read_sql_query(TOP_MOVERS_SQL, conn)


def run_readonly(sql: str) -> pd.DataFrame:
    """Console queries run on a read-only connection; only SELECT/WITH allowed."""
    s = sql.strip().rstrip(";")
    if not s.lower().startswith(("select", "with")) or ";" in s:
        raise ValueError("Only a single SELECT / WITH query is allowed.")
    ro = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(s, ro)
    finally:
        ro.close()
