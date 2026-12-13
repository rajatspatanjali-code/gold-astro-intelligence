"""Angel One SmartAPI market-data adapter.

Read-only market data only: this module never places or modifies orders.
Credentials are read exclusively from environment variables.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests

IST = ZoneInfo("Asia/Kolkata")
SCRIP_MASTER_URL = "https://margincalculator.angelone.in/OpenAPI_File/files/OpenAPIScripMaster.json"
INTERVALS = {"15m": ("FIFTEEN_MINUTE", 15), "1h": ("ONE_HOUR", 60)}
INSTRUMENTS = {"MCX Gold": "GOLD", "MCX Crude Oil": "CRUDEOIL"}


def credentials_status() -> tuple[bool, list[str]]:
    required = ["ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET"]
    missing = [key for key in required if not os.getenv(key)]
    return not missing, missing


def _credentials():
    ok, missing = credentials_status()
    if not ok:
        raise RuntimeError("Angel One setup incomplete. Missing Render environment variables: " + ", ".join(missing))
    return tuple(os.environ[k] for k in ["ANGEL_API_KEY", "ANGEL_CLIENT_CODE", "ANGEL_PIN", "ANGEL_TOTP_SECRET"])


def _smart_connect():
    try:
        import pyotp
        from SmartApi import SmartConnect
    except ImportError as exc:
        raise RuntimeError("Angel One SDK dependencies are not installed. Redeploy after installing requirements.") from exc
    api_key, client_code, pin, totp_secret = _credentials()
    api = SmartConnect(api_key)
    session = api.generateSession(client_code, pin, pyotp.TOTP(totp_secret).now())
    if not isinstance(session, dict) or not session.get("status"):
        message = session.get("message", "Authentication failed") if isinstance(session, dict) else "Authentication failed"
        raise RuntimeError("Angel One login failed: " + str(message))
    return api


def _load_scrip_master() -> pd.DataFrame:
    response = requests.get(SCRIP_MASTER_URL, timeout=25)
    response.raise_for_status()
    payload = response.json()
    frame = pd.DataFrame(payload)
    required = {"name", "symbol", "token", "expiry", "exch_seg", "instrumenttype"}
    if not required.issubset(frame.columns):
        raise RuntimeError("Angel One instrument master format changed; required fields are missing.")
    frame = frame[(frame.exch_seg == "MCX") & (frame.instrumenttype == "FUTCOM")].copy()
    frame["expiry_date"] = pd.to_datetime(frame.expiry, format="%d%b%Y", errors="coerce")
    return frame.dropna(subset=["expiry_date"])


def resolve_nearest_future(instrument: str, master: pd.DataFrame | None = None) -> dict:
    if instrument not in INSTRUMENTS:
        raise ValueError("Unsupported instrument.")
    frame = master if master is not None else _load_scrip_master()
    root = INSTRUMENTS[instrument]
    today = datetime.now(IST).date()
    matches = frame[(frame.name.astype(str).str.upper() == root) & (frame.expiry_date.dt.date >= today)]
    if matches.empty:
        raise RuntimeError(f"No upcoming MCX {root} futures contract found in Angel One instrument master.")
    row = matches.sort_values("expiry_date").iloc[0]
    return {"symbol": str(row.symbol), "token": str(row.token), "expiry": row.expiry_date.date().isoformat(),
            "lot_size": str(row.get("lotsize", ""))}


def _candles(api, contract: dict, interval_key: str, lookback_days: int) -> pd.DataFrame:
    interval, minutes = INTERVALS[interval_key]
    now = datetime.now(IST).replace(second=0, microsecond=0)
    start = now - timedelta(days=lookback_days)
    params = {"exchange": "MCX", "symboltoken": contract["token"], "interval": interval,
              "fromdate": start.strftime("%Y-%m-%d %H:%M"), "todate": now.strftime("%Y-%m-%d %H:%M")}
    response = api.getCandleData(params)
    if not isinstance(response, dict) or not response.get("status"):
        message = response.get("message", "Candle API request failed") if isinstance(response, dict) else "Candle API request failed"
        raise RuntimeError("Angel One candle API: " + str(message))
    rows = response.get("data") or []
    if not rows:
        raise RuntimeError(f"No {interval_key} candles returned for {contract['symbol']}. Check market hours and SmartAPI access.")
    frame = pd.DataFrame(rows, columns=["datetime", "open", "high", "low", "close", "volume"])
    frame["datetime"] = pd.to_datetime(frame["datetime"], errors="coerce")
    # SmartAPI candle timestamps represent candle start; engine requires candle-close timestamps.
    if frame["datetime"].dt.tz is None:
        frame["datetime"] = frame["datetime"].dt.tz_localize(IST)
    else:
        frame["datetime"] = frame["datetime"].dt.tz_convert(IST)
    frame["datetime"] = frame["datetime"] + pd.Timedelta(minutes=minutes)
    now_ts = pd.Timestamp.now(tz=IST)
    frame = frame[frame["datetime"] <= now_ts].copy()
    for col in ["open", "high", "low", "close", "volume"]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.dropna(subset=["datetime", "open", "high", "low", "close"])
    return frame.sort_values("datetime").drop_duplicates("datetime", keep="last").reset_index(drop=True)


def fetch_live_market_data(instrument: str) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Fetch recent closed 15m and 1h candles using a fresh authenticated session."""
    api = _smart_connect()
    contract = resolve_nearest_future(instrument)
    bars15 = _candles(api, contract, "15m", 12)
    bars1h = _candles(api, contract, "1h", 60)
    if len(bars15) < 60 or len(bars1h) < 55:
        raise RuntimeError("Not enough candles returned yet to calculate stable EMA/ATR signals.")
    return bars15, bars1h, contract
