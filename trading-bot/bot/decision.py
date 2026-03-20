"""
Phase 4a — Trade decision engine.
Combines technical signal + sentiment score + portfolio state.
"""

import logging

from bot.strategy import generate_signal
from bot.sentiment import analyze_sentiment
from bot.portfolio import load_portfolio
from config import RISK_PER_TRADE

logger = logging.getLogger("decision")

# Sentiment thresholds (from Phase 3 spec)
SENTIMENT_BUY_MIN = 0.5    # BUY cancelled if sentiment < this
SENTIMENT_SELL_DELAY = 0.6  # SELL delayed if sentiment > this


def should_trade(symbol: str) -> dict:
    """
    Evaluate whether to trade a symbol right now.

    Returns:
        {
            "action": "BUY" | "SELL" | "HOLD",
            "symbol": str,
            "price": float,
            "reason": str,
            "sentiment": float,
            "signal_data": dict,
        }
    """
    result = {
        "action": "HOLD",
        "symbol": symbol,
        "price": 0.0,
        "reason": "Aucun signal clair",
        "sentiment": 0.5,
        "signal_data": {},
    }

    try:
        # Step 1: technical signal
        signal_data = generate_signal(symbol)
        result["signal_data"] = signal_data
        result["price"] = signal_data.get("price", 0.0)
        raw_signal = signal_data.get("signal", "HOLD")
        indicators = signal_data.get("indicators", {})

        if raw_signal == "HOLD":
            result["reason"] = "Signal technique neutre (HOLD)"
            logger.info("[%s] Decision=HOLD (technical)", symbol)
            return result

        # Step 2: sentiment analysis
        sentiment_score = analyze_sentiment(symbol)
        result["sentiment"] = sentiment_score

        rsi = indicators.get("rsi", "N/A")
        macd = indicators.get("macd", "N/A")

        # Step 3: apply sentiment filters
        if raw_signal == "BUY":
            if sentiment_score < SENTIMENT_BUY_MIN:
                result["action"] = "HOLD"
                result["reason"] = (
                    f"Signal technique BUY annulé — sentiment trop négatif "
                    f"(score={sentiment_score:.2f} < {SENTIMENT_BUY_MIN})"
                )
                logger.info("[%s] Decision=HOLD (BUY cancelled by low sentiment %.2f)", symbol, sentiment_score)
                return result

            # Step 4: portfolio check
            portfolio = load_portfolio()
            if symbol in portfolio["positions"]:
                result["action"] = "HOLD"
                result["reason"] = f"Déjà en position sur {symbol}"
                logger.info("[%s] Decision=HOLD (already in position)", symbol)
                return result

            if portfolio["cash"] < RISK_PER_TRADE:
                result["action"] = "HOLD"
                result["reason"] = f"Cash insuffisant ({portfolio['cash']:.2f} < {RISK_PER_TRADE:.2f})"
                logger.info("[%s] Decision=HOLD (insufficient cash)", symbol)
                return result

            result["action"] = "BUY"
            result["reason"] = (
                f"SMA haussière + RSI={rsi} + Sentiment={sentiment_score:.2f}"
            )
            logger.info("[%s] Decision=BUY | Price=%.2f | Sentiment=%.2f", symbol, result["price"], sentiment_score)

        elif raw_signal == "SELL":
            if sentiment_score > SENTIMENT_SELL_DELAY:
                result["action"] = "HOLD"
                result["reason"] = (
                    f"Signal technique SELL retardé — marché encore confiant "
                    f"(score={sentiment_score:.2f} > {SENTIMENT_SELL_DELAY})"
                )
                logger.info("[%s] Decision=HOLD (SELL delayed by high sentiment %.2f)", symbol, sentiment_score)
                return result

            # Portfolio check: must hold the position to sell
            portfolio = load_portfolio()
            if symbol not in portfolio["positions"]:
                result["action"] = "HOLD"
                result["reason"] = f"Aucune position ouverte sur {symbol}"
                logger.info("[%s] Decision=HOLD (no open position to sell)", symbol)
                return result

            result["action"] = "SELL"
            result["reason"] = (
                f"SMA baissière + RSI={rsi} + Sentiment={sentiment_score:.2f}"
            )
            logger.info("[%s] Decision=SELL | Price=%.2f | Sentiment=%.2f", symbol, result["price"], sentiment_score)

    except Exception as exc:
        logger.error("[%s] should_trade error: %s", symbol, exc, exc_info=True)
        result["reason"] = f"Erreur interne: {exc}"

    return result
