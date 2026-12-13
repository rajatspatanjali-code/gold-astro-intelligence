import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from price_action_engine import normalize_ohlcv, build_signals, backtest
from angelone_feed import credentials_status, fetch_live_market_data
from streamlit_autorefresh import st_autorefresh

@st.cache_data(ttl=55, show_spinner=False)
def cached_live_data(selected_instrument):
    return fetch_live_market_data(selected_instrument)

IST = ZoneInfo("Asia/Kolkata")
st.set_page_config(page_title="Price Action Pro", page_icon="📈", layout="wide")
st.title("📈 Price Action Pro — MCX Gold & Crude")
st.caption("15m execution + 1h trend confirmation | closed-candle signals | multi-target risk plan")

with st.sidebar:
    st.header("Instrument & rules")
    instrument = st.selectbox("Instrument", ["MCX Gold", "MCX Crude Oil"])
    mode = st.radio("Data mode", ["Live Angel One", "CSV backtest"], help="Live mode reads market data only; it does not place orders.")
    min_score = st.slider("Minimum confluence (out of 5)", 3, 5, 4)
    max_risk_atr = st.slider("Maximum SL distance (ATR)", 0.5, 2.5, 1.5, 0.1)
    rr_target = st.selectbox("Backtest exit target (R)", [1.5, 2.0, 2.5, 3.0, 3.5], index=2)
    st.caption("Signals are evaluated only after the 15m candle closes. The latest available closed 1h candle is used.")
    auto_refresh = st.checkbox("Auto-refresh live data (60 sec)", value=False)
    if auto_refresh and mode == "Live Angel One":
        st_autorefresh(interval=60_000, limit=None, key="price_action_live_refresh")

st.warning("Research/decision-support only. No auto-order execution. Verify contract, expiry, liquidity, spread and broker quotes before acting.")
bars15 = bars1h = None
contract = None
if mode == "Live Angel One":
    configured, missing = credentials_status()
    if not configured:
        st.error("Live feed abhi configure nahi hai. Render par ye environment variables add karne hain: " + ", ".join(missing))
        st.markdown("[Open Render environment settings](https://dashboard.render.com/web/srv-dcf63atg1s2s739io2v0)")
        st.info("Values Render Dashboard → Environment mein add karo. API key, client code, PIN aur TOTP secret chat mein mat bhejna.")
    else:
        if st.button("Refresh live candles", type="primary"):
            st.cache_data.clear()
        with st.spinner("Angel One se latest closed MCX candles la rahe hain..."):
            try:
                bars15, bars1h, contract = cached_live_data(instrument)
                st.success(f"Connected • {contract['symbol']} • expiry {contract['expiry']} • updated {datetime.now(IST).strftime('%d-%m-%Y %H:%M:%S')} IST")
                m1, m2, m3 = st.columns(3)
                m1.metric("15m candles", len(bars15))
                m2.metric("1h candles", len(bars1h))
                m3.metric("Latest 15m close", f"{bars15.iloc[-1].close:,.2f}")
            except Exception as exc:
                st.error(f"Live data error: {type(exc).__name__}: {exc}")
else:
    st.subheader("Upload market data")
    c1, c2 = st.columns(2)
    with c1:
        f15 = st.file_uploader("15-minute OHLCV CSV", type=["csv"], key="m15")
    with c2:
        f1h = st.file_uploader("1-hour OHLCV CSV", type=["csv"], key="h1")
    st.caption("Required: datetime (or timestamp), open, high, low, close. Optional: volume. CSV timestamps must be candle CLOSE time.")
    if f15 and f1h:
        try:
            bars15 = normalize_ohlcv(pd.read_csv(f15))
            bars1h = normalize_ohlcv(pd.read_csv(f1h))
        except Exception as exc:
            st.error(f"CSV error: {type(exc).__name__}: {exc}")

if bars15 is not None and bars1h is not None:
    try:
        signals = build_signals(bars15, bars1h, min_score, max_risk_atr)
        st.subheader(f"{instrument} — latest confirmed setup")
        if signals.empty:
            st.info("No setup meets the selected confluence and tight-stop rules. No trade is a valid result.")
        else:
            latest = signals.iloc[-1]
            a, b, c, d = st.columns(4)
            a.metric("Signal", latest.side)
            b.metric("Confluence", f"{int(latest.score)}/5")
            c.metric("Reference close", f"{latest.reference_close:,.2f}")
            d.metric("Risk", f"{latest.risk_points:,.2f} pts")
            x, y, z = st.columns(3)
            x.metric("Stop Loss", f"{latest.stop_loss:,.2f}")
            y.metric("Target 1 (1.5R)", f"{latest.target_1:,.2f}")
            z.metric("Target 2 (2.5R)", f"{latest.target_2:,.2f}")
            st.metric("Target 3 (3.5R)", f"{latest.target_3:,.2f}")
            st.write("**Setup confirmation:** " + latest.reasons)
            st.caption(f"Signal candle close: {latest.timestamp} | Contract: {contract['symbol'] if contract else 'CSV data'}")
            st.dataframe(signals.tail(50), use_container_width=True, hide_index=True)
            st.download_button("Download signal history CSV", signals.to_csv(index=False).encode(), "price_action_signals.csv", "text/csv")
        st.subheader("Historical backtest")
        trades, all_signals = backtest(bars15, bars1h, min_score, max_risk_atr, rr_target)
        if trades.empty:
            st.info("No completed backtest trades for this data/rule combination.")
        else:
            wins = int((trades.pnl_points > 0).sum())
            gross_profit = trades.loc[trades.pnl_points > 0, "pnl_points"].sum()
            gross_loss = abs(trades.loc[trades.pnl_points < 0, "pnl_points"].sum())
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("Trades", len(trades))
            c2.metric("Win rate", f"{wins / len(trades) * 100:.1f}%")
            c3.metric("Net points", f"{trades.pnl_points.sum():+.2f}")
            c4.metric("Expectancy", f"{trades.R.mean():+.2f}R")
            c5.metric("Profit factor", f"{gross_profit / gross_loss:.2f}" if gross_loss else "—")
            st.caption("Next-bar-open entry; conservative stop-first if SL and target hit in the same candle. Brokerage, taxes, slippage and contract roll are excluded. In-sample results do not establish future profitability.")
            st.dataframe(trades, use_container_width=True, hide_index=True)
            st.download_button("Download backtest CSV", trades.to_csv(index=False).encode(), "price_action_backtest.csv", "text/csv")
    except Exception as exc:
        st.error(f"Analysis error: {type(exc).__name__}: {exc}")

st.divider()
st.subheader("Live connection & operating notes")
st.markdown("- Live mode downloads MCX candles from Angel One SmartAPI and recalculates only from completed candles. It is candle-refresh based, not a tick-by-tick WebSocket terminal.")
st.markdown("- The app automatically selects the nearest upcoming MCX GOLD or CRUDEOIL futures contract from Angel One's instrument master.")
st.markdown("- No orders are placed. Automatic execution is deliberately disabled.")
st.markdown("- Add secrets only in Render → Environment: ANGEL_API_KEY, ANGEL_CLIENT_CODE, ANGEL_PIN, ANGEL_TOTP_SECRET.")
st.markdown("- Refresh the app after market candle closes to get updated signals. Render free instances may sleep when idle.")
