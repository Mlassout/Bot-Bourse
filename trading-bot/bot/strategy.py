"""
Phase 2 — Technical analysis and signal generation.
Indicators: SMA20, SMA50, RSI14, MACD(12/26/9), Bollinger Bands(20,2)
"""

import logging
from datetime import datetime, UTC

import pandas as pd
import ta

from bot.market import get_historical_data, get_current_price

logger = logging.getLogger("strategy")

# Bollinger Band proximity threshold (within 1% of the band)
BB_PROXIMITY_PCT = 0.01


def calculate_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add technical indicators to the OHLCV DataFrame.
    Returns the same DataFrame with extra columns.
    """
    df = df.copy()

    # SMA
    df["sma20"] = ta.trend.sma_indicator(df["Close"], window=20)
    df["sma50"] = ta.trend.sma_indicator(df["Close"], window=50)

    # RSI
    df["rsi"] = ta.momentum.rsi(df["Close"], window=14)

    # MACD
    macd = ta.trend.MACD(df["Close"], window_fast=12, window_slow=26, window_sign=9)
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()
    df["macd_diff"] = macd.macd_diff()

    # Bollinger Bands
    bb = ta.volatility.BollingerBands(df["Close"], window=20, window_dev=2)
    df["bb_upper"] = bb.bollinger_hband()
    df["bb_lower"] = bb.bollinger_lband()
    df["bb_mid"] = bb.bollinger_mavg()

    return df


def generate_signal(symbol: str) -> dict:
    """
    Generate a BUY / SELL / HOLD signal for the given symbol.

    Returns:
        {
            "symbol": str,
            "signal": "BUY" | "SELL" | "HOLD",
            "price": float,
            "indicators": dict,
            "timestamp": str,
        }
    """
    default = {
        "symbol": symbol,
        "signal": "HOLD",
        "price": 0.0,
        "indicators": {},
        "timestamp": datetime.now(UTC).isoformat(),
    }

    try:
        df = get_historical_data(symbol, period="3mo", interval="1d")
        if df is None or len(df) < 55:
            logger.warning("[%s] Not enough data to generate signal (need ≥55 rows)", symbol)
            return default

        df = calculate_indicators(df)

        # Drop rows without full indicator data
        df.dropna(inplace=True)
        if df.empty:
            logger.warning("[%s] All rows NaN after indicator calc", symbol)
            return default

        last = df.iloc[-1]
        price = float(last["Close"])

        sma20 = float(last["sma20"])
        sma50 = float(last["sma50"])
        rsi = float(last["rsi"])
        macd = float(last["macd"])
        macd_signal = float(last["macd_signal"])
        bb_upper = float(last["bb_upper"])
        bb_lower = float(last["bb_lower"])

        indicators = {
            "sma20": round(sma20, 2),
            "sma50": round(sma50, 2),
            "rsi": round(rsi, 2),
            "macd": round(macd, 4),
            "macd_signal": round(macd_signal, 4),
            "bb_upper": round(bb_upper, 2),
            "bb_lower": round(bb_lower, 2),
        }

        # --- BUY conditions ---
        buy_trend = sma20 > sma50
        buy_rsi = rsi < 70
        buy_bb = price <= bb_lower * (1 + BB_PROXIMITY_PCT)
        buy_macd = macd > macd_signal

        # --- SELL conditions ---
        sell_trend = sma20 < sma50
        sell_rsi = rsi > 70
        sell_bb = price >= bb_upper * (1 - BB_PROXIMITY_PCT)
        sell_macd = macd < macd_signal

        buy_score = sum([buy_trend, buy_rsi, buy_bb, buy_macd])
        sell_score = sum([sell_trend, sell_rsi, sell_bb, sell_macd])

        if buy_score >= 3 and buy_score > sell_score:
            signal = "BUY"
        elif sell_score >= 3 and sell_score > buy_score:
            signal = "SELL"
        else:
            signal = "HOLD"

        result = {
            "symbol": symbol,
            "signal": signal,
            "price": round(price, 2),
            "indicators": indicators,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        logger.info(
            "[%s] Signal=%s | Price=%.2f | SMA20=%.2f | SMA50=%.2f | RSI=%.1f | MACD=%.4f",
            symbol, signal, price, sma20, sma50, rsi, macd,
        )
        return result

    except Exception as exc:
        logger.error("[%s] generate_signal error: %s", symbol, exc, exc_info=True)
        return default
