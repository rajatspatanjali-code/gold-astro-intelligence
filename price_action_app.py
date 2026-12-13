import streamlit as st
import pandas as pd
from price_action_engine import normalize_ohlcv, build_signals, backtest

st.set_page_config(page_title="Price Action Pro", page_icon="📈", layout="wide")
st.title("📈 Price Action Pro — Gold & Crude")
st.caption("15-minute execution + 1-hour trend filter | Structure, liquidity sweep, BOS, engulfing and FVG")
st.warning("Research tool only. Signals are generated from uploaded OHLCV data. Live MCX quotes require a connected broker/data-feed API; this build does not invent live prices or place orders.")

with st.sidebar:
    st.header("Signal rules")
    instrument = st.selectbox("Instrument", ["MCX Gold", "MCX Crude Oil"])
    min_score = st.slider("Minimum confluence (out of 5)", 3, 5, 4)
    max_risk_atr = st.slider("Maximum SL distance (ATR)", 0.5, 2.5, 1.5, 0.1)
    rr_target = st.selectbox("Backtest target R", [1.5, 2.0, 2.5, 3.0, 3.5], index=2)
    st.caption("Signals only after 15m candle close; 1H trend uses the latest available closed hourly candle.")

st.subheader("Upload market data")
c1,c2 = st.columns(2)
with c1:
    f15 = st.file_uploader("15-minute OHLCV CSV", type=["csv"], key="m15")
with c2:
    f1h = st.file_uploader("1-hour OHLCV CSV", type=["csv"], key="h1")
st.caption("Required columns: datetime (or timestamp), open, high, low, close. Optional volume. Timestamps must represent candle CLOSE time in one consistent timezone.")
if f15 and f1h:
    try:
        m15 = normalize_ohlcv(pd.read_csv(f15))
        h1 = normalize_ohlcv(pd.read_csv(f1h))
        signals = build_signals(m15, h1, min_score, max_risk_atr)
        st.subheader(f"{instrument} — latest confirmed setup")
        if signals.empty:
            st.info("No setup meets the selected confluence and tight-stop rules. No trade is a valid result.")
        else:
            latest = signals.iloc[-1]
            a,b,c,d = st.columns(4)
            a.metric("Signal", latest.side)
            b.metric("Confluence", f'{int(latest.score)}/5')
            c.metric("Reference close", f'{latest.reference_close:,.2f}')
            d.metric("Risk", f'{latest.risk_points:,.2f} pts')
            x,y,z = st.columns(3)
            x.metric("Stop Loss", f'{latest.stop_loss:,.2f}')
            y.metric("Target 1", f'{latest.target_1:,.2f}')
            z.metric("Target 2", f'{latest.target_2:,.2f}')
            st.metric("Target 3", f'{latest.target_3:,.2f}')
            st.write("**Confirmation:** " + latest.reasons)
            st.dataframe(signals.tail(50), use_container_width=True, hide_index=True)
        st.subheader("Historical backtest")
        trades, all_signals = backtest(m15, h1, min_score, max_risk_atr, rr_target)
        if trades.empty:
            st.info("No completed backtest trades for this data/rule combination.")
        else:
            wins = int((trades.pnl_points > 0).sum())
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("Trades", len(trades))
            c2.metric("Win rate", f"{wins/len(trades)*100:.1f}%")
            c3.metric("Net points", f'{trades.pnl_points.sum():+.2f}')
            c4.metric("Expectancy (R)", f'{trades.R.mean():+.2f}R')
            st.caption("Next-bar-open entry; stop is assumed first if stop and target are both touched in one candle. Brokerage, taxes, slippage and contract roll are excluded. Validate out-of-sample.")
            st.dataframe(trades, use_container_width=True, hide_index=True)
            st.download_button("Download backtest CSV", trades.to_csv(index=False).encode(), "price_action_backtest.csv", "text/csv")
    except Exception as exc:
        st.error(f"Data/analysis error: {type(exc).__name__}: {exc}")
else:
    st.info("Dono timeframes ki CSV upload karoge to setup scanner aur backtest chalega.")
st.subheader("Live signal connection")
st.info("Live mode is not active yet. Connect an MCX-authorized broker/data feed (for example, your Angel One SmartAPI account) through secure Render environment variables. Never paste API secret, password, PIN or TOTP into this chat. No automatic order placement is enabled.")
st.markdown("**Method:** 1H EMA20/EMA50 trend alignment + 15m liquidity sweep / break of structure / engulfing / fair-value-gap confluence. Stops use recent structure with ATR buffer; targets are 1.5R, 2.5R and 3.5R. These are testable rules, not guaranteed profitable signals.")
