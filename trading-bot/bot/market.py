"""
Phase 1 — Market data via Yahoo Finance (yfinance).
"""

import logging
from datetime import datetime, time
import pytz
import yfinance as yf
import pandas as pd

logger = logging.getLogger("market")


def get_current_price(symbol: str) -> float | None:
    """Return the latest close price for the given symbol, or None on error."""
    try:
        ticker = yf.Ticker(symbol)
        data = ticker.history(period="1d", interval="1m")
        if data.empty:
            logger.warning("[%s] Empty price data returned by yfinance", symbol)
            return None
        price = float(data["Close"].iloc[-1])
        logger.info("[%s] Current price: %.2f", symbol, price)
        return price
    except Exception as exc:
        logger.error("[%s] get_current_price error: %s", symbol, exc)
        return None


def get_historical_data(symbol: str, period: str = "3mo", interval: str = "1d") -> pd.DataFrame | None:
    """
    Return OHLCV DataFrame for the given period/interval.
    Columns: Open, High, Low, Close, Volume
    """
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval)
        if df.empty:
            logger.warning("[%s] Empty historical data", symbol)
            return None
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.dropna(inplace=True)
        logger.info("[%s] Historical data fetched: %d rows (%s/%s)", symbol, len(df), period, interval)
        return df
    except Exception as exc:
        logger.error("[%s] get_historical_data error: %s", symbol, exc)
        return None


def get_intraday_data(symbol: str, period: str = "5d", interval: str = "15m") -> pd.DataFrame | None:
    """Return intraday OHLCV DataFrame (15m candles by default)."""
    try:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval)
        if df.empty:
            logger.warning("[%s] Empty intraday data", symbol)
            return None
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.dropna(inplace=True)
        logger.info("[%s] Intraday data fetched: %d rows (%s/%s)", symbol, len(df), period, interval)
        return df
    except Exception as exc:
        logger.error("[%s] get_intraday_data error: %s", symbol, exc)
        return None


def is_market_open() -> bool:
    """Return True if NYSE is currently open (Mon-Fri, 09:30-16:00 ET)."""
    try:
        et = pytz.timezone("America/New_York")
        now = datetime.now(et)
        if now.weekday() >= 5:  # Saturday=5, Sunday=6
            return False
        market_open = time(9, 30)
        market_close = time(16, 0)
        return market_open <= now.time() < market_close
    except Exception as exc:
        logger.error("is_market_open error: %s", exc)
        return False
