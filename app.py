"""StockLens – Stock Market Analytics Dashboard (Python + SQL).  Run: streamlit run app.py"""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import analytics as an
import db

st.set_page_config(page_title="StockLens Analytics", page_icon="📈", layout="wide")
st.markdown("""
<style>
.stApp{background:linear-gradient(180deg,#0b1220 0%,#0f172a 100%)}
[data-testid="stSidebar"]{background:#0a0f1c;border-right:1px solid #1e293b}
[data-testid="stMetric"]{background:#111a2e;border:1px solid #1e293b;border-radius:12px;padding:14px 16px}
h1,h2,h3{letter-spacing:-.02em} .brand{font-size:1.9rem;font-weight:700;color:#2dd4bf}
.sub{color:#94a3b8;margin-top:-10px;margin-bottom:14px}
</style>""", unsafe_allow_html=True)

T = "plotly_dark"
conn = db.connect()
if db.row_count(conn) == 0:
    db.load_all(conn, "demo")

# ---------- Sidebar ----------
st.sidebar.markdown("### 📈 StockLens")
source = st.sidebar.radio("Data source", ["Demo data (offline)", "Live (Yahoo Finance)"])
extra = st.sidebar.text_input("Add ticker (e.g. WIPRO.NS, TSLA)").strip().upper()
if st.sidebar.button("⟳ Load / refresh data", use_container_width=True):
    src = "live" if source.startswith("Live") else "demo"
    syms = list(db.WATCHLIST) + ([extra] if extra else [])
    with st.spinner("Loading into SQL database..."):
        errs = db.load_all(conn, src, "2y", syms)
    st.sidebar.success("Database updated") if not errs else st.sidebar.warning("\n".join(errs))

syms = db.symbols(conn)
symbol = st.sidebar.selectbox("Stock", syms)
rng_days = st.sidebar.select_slider("Range", [30, 90, 180, 365, 730], value=365,
                                    format_func=lambda d: {30: "1M", 90: "3M", 180: "6M", 365: "1Y", 730: "2Y"}[d])
st.sidebar.caption("Educational project. Not investment advice.")

full = db.get_prices(conn, symbol)
df = full.tail(int(rng_days * 252 / 365))
close = df["close"]

st.markdown('<div class="brand">StockLens Analytics</div>', unsafe_allow_html=True)
st.markdown(f'<div class="sub">{symbol} · {db.WATCHLIST.get(symbol, (symbol,))[0]} · data through {df.index[-1]:%d %b %Y}</div>', unsafe_allow_html=True)

tabs = st.tabs(["Overview", "Technicals", "Risk", "Compare", "Backtest", "SQL Console"])

# ---------- Overview ----------
with tabs[0]:
    chg = close.iloc[-1] / close.iloc[-2] - 1
    c = st.columns(5)
    c[0].metric("Last close", f"{close.iloc[-1]:,.2f}", f"{chg:+.2%}")
    c[1].metric("Period high", f"{df.high.max():,.2f}")
    c[2].metric("Period low", f"{df.low.min():,.2f}")
    c[3].metric("Avg volume", f"{df.volume.mean():,.0f}")
    c[4].metric("Period return", f"{close.iloc[-1] / close.iloc[0] - 1:+.2%}")

    o1, o2, o3 = st.columns(3)
    show20 = o1.checkbox("SMA 20", True); show50 = o2.checkbox("SMA 50", True); showbb = o3.checkbox("Bollinger Bands")
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.75, .25], vertical_spacing=.03)
    fig.add_trace(go.Candlestick(x=df.index, open=df.open, high=df.high, low=df.low, close=df.close, name="Price"), 1, 1)
    if show20: fig.add_trace(go.Scatter(x=df.index, y=an.sma(full.close, 20).loc[df.index], name="SMA 20", line=dict(width=1.4)), 1, 1)
    if show50: fig.add_trace(go.Scatter(x=df.index, y=an.sma(full.close, 50).loc[df.index], name="SMA 50", line=dict(width=1.4)), 1, 1)
    if showbb:
        u, m, l = an.bollinger(full.close)
        for s_, n_ in ((u, "BB upper"), (l, "BB lower")):
            fig.add_trace(go.Scatter(x=df.index, y=s_.loc[df.index], name=n_, line=dict(width=1, dash="dot")), 1, 1)
    colors = ["#22c55e" if c_ >= o_ else "#ef4444" for c_, o_ in zip(df.close, df.open)]
    fig.add_trace(go.Bar(x=df.index, y=df.volume, marker_color=colors, name="Volume"), 2, 1)
    fig.update_layout(template=T, height=560, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=10, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", legend=dict(orientation="h"))
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("Top gainers & losers (SQL)")
    mv = db.top_movers(conn)
    g, l = st.columns(2)
    g.caption("Gainers"); g.dataframe(mv.head(3), hide_index=True, use_container_width=True)
    l.caption("Losers"); l.dataframe(mv.tail(3).iloc[::-1], hide_index=True, use_container_width=True)

# ---------- Technicals ----------
with tabs[1]:
    r = an.rsi(full.close).loc[df.index]
    f = go.Figure(go.Scatter(x=r.index, y=r, name="RSI", line=dict(color="#2dd4bf")))
    f.add_hrect(y0=70, y1=100, fillcolor="red", opacity=.1, line_width=0)
    f.add_hrect(y0=0, y1=30, fillcolor="green", opacity=.1, line_width=0)
    f.update_layout(template=T, height=280, title="RSI (14)", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(f, use_container_width=True)
    last = r.iloc[-1]
    st.info(f"RSI now **{last:.1f}** → " + ("Overbought" if last > 70 else "Oversold" if last < 30 else "Neutral"))

    line, sig, hist = an.macd(full.close)
    m = go.Figure()
    m.add_trace(go.Bar(x=df.index, y=hist.loc[df.index], name="Histogram",
                       marker_color=["#22c55e" if v >= 0 else "#ef4444" for v in hist.loc[df.index]]))
    m.add_trace(go.Scatter(x=df.index, y=line.loc[df.index], name="MACD"))
    m.add_trace(go.Scatter(x=df.index, y=sig.loc[df.index], name="Signal"))
    m.update_layout(template=T, height=300, title="MACD (12, 26, 9)", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(m, use_container_width=True)

# ---------- Risk ----------
with tabs[2]:
    rm = an.risk_metrics(close)
    cols = st.columns(4)
    for i, (k, v) in enumerate(rm.items()):
        cols[i % 4].metric(k, f"{v:.2f}" if k == "Sharpe ratio" else f"{v:.2%}")
    dd = an.drawdown_series(close)
    d = go.Figure(go.Scatter(x=dd.index, y=dd, fill="tozeroy", line=dict(color="#ef4444"), name="Drawdown"))
    d.update_layout(template=T, height=280, title="Drawdown", yaxis_tickformat=".0%", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(d, use_container_width=True)
    h = go.Figure(go.Histogram(x=close.pct_change().dropna(), nbinsx=50, marker_color="#2dd4bf"))
    h.update_layout(template=T, height=280, title="Daily return distribution", xaxis_tickformat=".1%", margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(h, use_container_width=True)

# ---------- Compare ----------
with tabs[3]:
    pick = st.multiselect("Stocks", syms, default=syms[:4])
    if len(pick) >= 2:
        cm = db.get_close_matrix(conn, pick).tail(int(rng_days * 252 / 365))
        norm = cm / cm.iloc[0] * 100
        fig = go.Figure([go.Scatter(x=norm.index, y=norm[c_], name=c_) for c_ in norm])
        fig.update_layout(template=T, height=380, title="Performance (rebased to 100)", margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)
        corr = cm.pct_change().dropna().corr()
        hm = go.Figure(go.Heatmap(z=corr.values, x=corr.columns, y=corr.index, zmin=-1, zmax=1,
                                  colorscale="RdBu", text=corr.round(2).values, texttemplate="%{text}"))
        hm.update_layout(template=T, height=420, title="Return correlation", margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(hm, use_container_width=True)
        st.download_button("⬇ Export comparison (CSV)", norm.to_csv().encode(), "comparison.csv", "text/csv")
    else:
        st.info("Select at least two stocks.")

# ---------- Backtest ----------
with tabs[4]:
    a, b = st.columns(2)
    fast = a.slider("Fast SMA", 5, 50, 20); slow = b.slider("Slow SMA", 20, 200, 50)
    if fast >= slow:
        st.warning("Fast SMA must be shorter than Slow SMA.")
    else:
        strat, hold, cross, trades, pos = an.backtest_sma(full.close, fast, slow)
        strat, hold = strat.loc[df.index], hold.loc[df.index]
        k = st.columns(4)
        k[0].metric("Strategy return", f"{strat.iloc[-1] / strat.iloc[0] - 1:+.2%}")
        k[1].metric("Buy & hold", f"{hold.iloc[-1] / hold.iloc[0] - 1:+.2%}")
        k[2].metric("Strategy max DD", f"{an.max_drawdown(strat):.2%}")
        k[3].metric("Trades (entries)", trades)
        fig = go.Figure([go.Scatter(x=strat.index, y=strat, name="SMA crossover"),
                         go.Scatter(x=hold.index, y=hold, name="Buy & hold")])
        fig.update_layout(template=T, height=380, title="Equity curve (₹/$ 100,000 start)", margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, use_container_width=True)
        sig = cross.loc[df.index]
        events = pd.DataFrame({"date": sig[sig != 0].index.strftime("%Y-%m-%d"),
                               "signal": ["BUY" if v == 1 else "SELL" for v in sig[sig != 0]],
                               "price": close.loc[sig[sig != 0].index].round(2).values})
        st.caption("Signal log"); st.dataframe(events.tail(15), hide_index=True, use_container_width=True)

# ---------- SQL Console ----------
with tabs[5]:
    preset = st.selectbox("Preset query", list(db.PRESET_QUERIES))
    sql = st.text_area("SQL (read-only)", db.PRESET_QUERIES[preset], height=140)
    st.caption("Tables: stocks, prices · View: v_daily_returns")
    if st.button("Run query"):
        try:
            res = db.run_readonly(sql)
            st.dataframe(res, hide_index=True, use_container_width=True)
            st.download_button("⬇ Download CSV", res.to_csv(index=False).encode(), "query.csv", "text/csv")
        except Exception as e:
            st.error(str(e))
