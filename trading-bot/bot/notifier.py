"""
Phase 5 — Discord webhook notifications.
"""

import logging
from datetime import datetime

import requests

from config import DISCORD_WEBHOOK_URL

logger = logging.getLogger("notifier")

_TIMESTAMP_FMT = "%Y-%m-%d %H:%M:%S"


def _post(payload: dict) -> bool:
    """Send a raw payload to the Discord webhook. Returns True on success."""
    if not DISCORD_WEBHOOK_URL:
        logger.warning("DISCORD_WEBHOOK_URL not set — skipping notification")
        return False
    try:
        resp = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=10)
        resp.raise_for_status()
        return True
    except Exception as exc:
        logger.error("Discord webhook error: %s", exc)
        return False


def _now() -> str:
    return datetime.now().strftime(_TIMESTAMP_FMT)


def send_buy_alert(
    symbol: str,
    price: float,
    amount: float,
    reason: str,
    sentiment_score: float,
    vader_score: float = 0.0,
    finbert_score: float = 0.0,
) -> None:
    """Send a BUY order embed to Discord."""
    description = (
        f"💰 **Prix actuel :** {price:.2f} $\n"
        f"📦 **Montant à investir :** {amount:,.0f} $\n"
        f"🧠 **Sentiment :** VADER={vader_score:.2f} | FinBERT={finbert_score:.2f} | Score={sentiment_score:.2f}\n"
        f"📊 **Raison :** {reason}\n"
        f"⏰ {_now()}\n"
        f"👉 **Action requise :** Achète sur ton broker maintenant !"
    )
    payload = {
        "embeds": [
            {
                "title": f"🟢 ORDRE D'ACHAT — ${symbol}",
                "description": description,
                "color": 0x00FF88,
            }
        ]
    }
    logger.info("[NOTIFY] BUY alert sent for %s", symbol)
    _post(payload)


def send_sell_alert(
    symbol: str,
    price: float,
    pnl: float,
    reason: str,
) -> None:
    """Send a SELL order embed to Discord."""
    pnl_pct = 0.0
    sign = "+" if pnl >= 0 else ""
    description = (
        f"💰 **Prix actuel :** {price:.2f} $\n"
        f"📈 **P&L estimé :** {sign}{pnl:.2f} $\n"
        f"📊 **Raison :** {reason}\n"
        f"⏰ {_now()}\n"
        f"👉 **Action requise :** Vends sur ton broker maintenant !"
    )
    payload = {
        "embeds": [
            {
                "title": f"🔴 ORDRE DE VENTE — ${symbol}",
                "description": description,
                "color": 0xFF4455,
            }
        ]
    }
    logger.info("[NOTIFY] SELL alert sent for %s | PnL: %.2f", symbol, pnl)
    _post(payload)


def send_portfolio_summary(summary: dict) -> None:
    """Send the daily portfolio summary embed to Discord."""
    positions = summary.get("positions", {})
    held = ", ".join(positions.keys()) if positions else "Aucune"
    pnl = summary.get("total_pnl", 0.0)
    sign = "+" if pnl >= 0 else ""

    description = (
        f"💼 **Cash disponible :** {summary.get('cash', 0):.2f} $\n"
        f"📈 **P&L total :** {sign}{pnl:.2f} $\n"
        f"🏦 **Positions ouvertes :** {held}\n"
        f"🔢 **Trades totaux :** {summary.get('total_trades', 0)}\n"
        f"⏰ {_now()}"
    )
    payload = {
        "embeds": [
            {
                "title": "📊 RÉSUMÉ JOURNALIER — Route Bot",
                "description": description,
                "color": 0x5865F2,
            }
        ]
    }
    logger.info("[NOTIFY] Portfolio summary sent")
    _post(payload)


def send_error(message: str) -> None:
    """Send an error notification to Discord."""
    payload = {
        "embeds": [
            {
                "title": "⚠️ ERREUR — Route Bot",
                "description": f"```\n{message[:1900]}\n```\n⏰ {_now()}",
                "color": 0xFF8800,
            }
        ]
    }
    logger.error("[NOTIFY] Error alert: %s", message)
    _post(payload)
