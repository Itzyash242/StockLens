# StockLens – Stock Market Analysis (Python + SQL)

Professional dark-themed analytics dashboard built with **Python, SQLite (SQL), Pandas, Plotly, Streamlit**.

<img width="2880" height="1800" alt="stocklens" src="https://github.com/user-attachments/assets/40a22d78-15f8-4403-a1d3-b97d2286f0be" />

#Live on: https://expensetracker-webs.netlify.app

## Features
1. SQL database (stocks, prices, indexed, window-function view)
2. Live data ingestion from Yahoo Finance + offline demo-data fallback
3. Custom ticker support (add any symbol)
4. Interactive candlestick chart with volume
5. SMA 20 / 50 overlays
6. Bollinger Bands
7. RSI with overbought/oversold signal
8. MACD with histogram
9. Risk metrics: annual return, volatility, Sharpe, max drawdown, VaR 95%
10. Drawdown chart & return distribution
11. Top gainers/losers via SQL CTE query
12. Multi-stock comparison (rebased) + correlation heatmap
13. SMA-crossover backtest vs buy & hold, with signal log
14. Read-only SQL console with preset queries
15. CSV export

## Run
```
pip install -r requirements.txt
streamlit run app.py
```
Pick "Live (Yahoo Finance)" in the sidebar and press *Load / refresh data* for real prices.
