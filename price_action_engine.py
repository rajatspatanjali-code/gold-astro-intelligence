"""Multi-timeframe price-action engine. Research tool; no performance guarantee."""
from __future__ import annotations
import pandas as pd
import numpy as np

REQUIRED = {"open", "high", "low", "close"}

def normalize_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    df = frame.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    if "datetime" in df.columns:
        df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
        df = df.set_index("datetime")
    elif "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        df = df.set_index("timestamp")
    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("CSV needs a datetime/timestamp column or DatetimeIndex.")
    missing = REQUIRED - set(df.columns)
    if missing:
        raise ValueError("Missing OHLC columns: " + ", ".join(sorted(missing)))
    for col in REQUIRED:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=list(REQUIRED)).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    if df.empty:
        raise ValueError("No valid OHLC rows found.")
    return df

def _indicators(df: pd.DataFrame) -> pd.DataFrame:
    x = df.copy()
    prev = x["close"].shift(1)
    tr = pd.concat([(x.high-x.low), (x.high-prev).abs(), (x.low-prev).abs()], axis=1).max(axis=1)
    x["atr"] = tr.rolling(14, min_periods=14).mean()
    x["ema20"] = x.close.ewm(span=20, adjust=False).mean()
    x["ema50"] = x.close.ewm(span=50, adjust=False).mean()
    x["prior_high"] = x.high.shift(1).rolling(12, min_periods=8).max()
    x["prior_low"] = x.low.shift(1).rolling(12, min_periods=8).min()
    x["bos_high"] = x.high.shift(1).rolling(8, min_periods=6).max()
    x["bos_low"] = x.low.shift(1).rolling(8, min_periods=6).min()
    x["swing_low"] = x.low.shift(1).rolling(5, min_periods=3).min()
    x["swing_high"] = x.high.shift(1).rolling(5, min_periods=3).max()
    x["bull_sweep"] = (x.low < x.prior_low) & (x.close > x.prior_low)
    x["bear_sweep"] = (x.high > x.prior_high) & (x.close < x.prior_high)
    prev_open, prev_close = x.open.shift(1), x.close.shift(1)
    x["bull_engulf"] = (x.close > x.open) & (prev_close < prev_open) & (x.close >= prev_open) & (x.open <= prev_close)
    x["bear_engulf"] = (x.close < x.open) & (prev_close > prev_open) & (x.close <= prev_open) & (x.open >= prev_close)
    x["bull_fvg"] = x.low > x.high.shift(2)
    x["bear_fvg"] = x.high < x.low.shift(2)
    x["bull_bos"] = x.close > x.bos_high
    x["bear_bos"] = x.close < x.bos_low
    return x

def build_signals(bars15: pd.DataFrame, bars1h: pd.DataFrame, min_score: int = 4,
                  max_risk_atr: float = 1.5, rr_targets=(1.5, 2.5, 3.5)) -> pd.DataFrame:
    """Signals are formed only from closed 15m bars and latest available 1h bar."""
    m15, h1 = _indicators(normalize_ohlcv(bars15)), _indicators(normalize_ohlcv(bars1h))
    h = h1[["close", "ema20", "ema50"]].rename(columns={"close":"h_close","ema20":"h_ema20","ema50":"h_ema50"})
    # Backward as-of join: never use a future hourly candle.
    left = m15.reset_index().rename(columns={m15.index.name or "index":"timestamp"})
    right = h.reset_index().rename(columns={h.index.name or "index":"timestamp"}).sort_values("timestamp")
    left = left.sort_values("timestamp")
    joined = pd.merge_asof(left, right, on="timestamp", direction="backward")
    rows = []
    for _, r in joined.iterrows():
        vals = [r.get(k) for k in ("atr","h_ema20","h_ema50","prior_high","prior_low","swing_low","swing_high")]
        if any(pd.isna(v) for v in vals):
            continue
        bull_trend = r.h_close > r.h_ema20 > r.h_ema50
        bear_trend = r.h_close < r.h_ema20 < r.h_ema50
        bull_flags = {"1H trend":bull_trend, "Liquidity sweep":bool(r.bull_sweep),
                      "BOS":bool(r.bull_bos), "Engulfing":bool(r.bull_engulf), "FVG":bool(r.bull_fvg)}
        bear_flags = {"1H trend":bear_trend, "Liquidity sweep":bool(r.bear_sweep),
                      "BOS":bool(r.bear_bos), "Engulfing":bool(r.bear_engulf), "FVG":bool(r.bear_fvg)}
        for side, flags in (("BUY",bull_flags),("SELL",bear_flags)):
            score = sum(bool(v) for v in flags.values())
            if score < min_score or not flags["1H trend"]:
                continue
            atr = float(r.atr)
            entry_ref = float(r.close)
            if side == "BUY":
                sl = min(float(r.swing_low), float(r.low)) - 0.15*atr
                risk = entry_ref - sl
                if risk <= 0 or risk > max_risk_atr*atr: continue
                targets = [entry_ref + risk*rr for rr in rr_targets]
            else:
                sl = max(float(r.swing_high), float(r.high)) + 0.15*atr
                risk = sl - entry_ref
                if risk <= 0 or risk > max_risk_atr*atr: continue
                targets = [entry_ref - risk*rr for rr in rr_targets]
            rows.append({"timestamp":r.timestamp,"side":side,"reference_close":entry_ref,
                         "stop_loss":sl,"risk_points":risk,"target_1":targets[0],
                         "target_2":targets[1],"target_3":targets[2],"rr":"1:1.5 / 1:2.5 / 1:3.5",
                         "score":score,"reasons":", ".join(k for k,v in flags.items() if v)})
    return pd.DataFrame(rows)

def backtest(bars15: pd.DataFrame, bars1h: pd.DataFrame, min_score=4,
             max_risk_atr=1.5, rr_target=2.5, max_holding_bars=32):
    """Next-bar-open entry; conservative stop-first handling if SL and target hit same bar."""
    m = normalize_ohlcv(bars15)
    sig = build_signals(m, bars1h, min_score, max_risk_atr)
    trades = []
    for _, s in sig.iterrows():
        loc = m.index.searchsorted(s.timestamp, side="right")
        if loc >= len(m): continue
        entry_time = m.index[loc]
        entry = float(m.iloc[loc].open)
        side = s.side
        sl = float(s.stop_loss)
        risk = entry-sl if side=="BUY" else sl-entry
        if risk <= 0: continue
        target = entry + risk*rr_target if side=="BUY" else entry-risk*rr_target
        outcome, exit_price, exit_time = "TIME", float(m.iloc[min(loc+max_holding_bars-1,len(m)-1)].close), m.index[min(loc+max_holding_bars-1,len(m)-1)]
        end = min(loc+max_holding_bars, len(m))
        for j in range(loc,end):
            bar = m.iloc[j]
            if side=="BUY":
                hit_sl, hit_tp = bar.low <= sl, bar.high >= target
            else:
                hit_sl, hit_tp = bar.high >= sl, bar.low <= target
            if hit_sl: outcome,exit_price,exit_time="SL",sl,m.index[j]; break
            if hit_tp: outcome,exit_price,exit_time="TARGET",target,m.index[j]; break
        pnl = (exit_price-entry) if side=="BUY" else (entry-exit_price)
        trades.append({"signal_time":s.timestamp,"entry_time":entry_time,"side":side,"entry":entry,
                       "stop_loss":sl,"target":target,"exit_time":exit_time,"exit":exit_price,
                       "outcome":outcome,"pnl_points":pnl,"R":pnl/risk,"score":int(s.score)})
    return pd.DataFrame(trades), sig
