"""
Route Bot — Main orchestration.

Starts two parallel threads:
  1. FastAPI dashboard (uvicorn)
  2. Async trading loop (asyncio)

Daily portfolio summary is scheduled at 17:00 ET via APScheduler.
"""

import asyncio
import logging
import threading
from datetime import datetime

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

import config  # noqa: side-effect — sets up logging
from bot.decision import should_trade
from bot.market import get_current_price, is_market_open
from bot.notifier import send_buy_alert, send_error, send_portfolio_summary, send_sell_alert
from bot.portfolio import buy, check_stop_loss, check_take_profit, get_summary, load_portfolio, sell
from config import CHECK_INTERVAL_MINUTES, RISK_PER_TRADE, SYMBOLS

logger = logging.getLogger("main")


# ---------------------------------------------------------------------------
# Scheduled tasks
# ---------------------------------------------------------------------------

async def daily_summary():
    """Send portfolio summary at 17:00 ET."""
    logger.info("Sending daily portfolio summary…")
    summary = get_summary()
    send_portfolio_summary(summary)


# ---------------------------------------------------------------------------
# Core trading loop
# ---------------------------------------------------------------------------

async def run_bot():
    logger.info("=== Route Bot starting ===")
    logger.info("Symbols: %s", ", ".join(SYMBOLS))

    # Set up daily summary scheduler
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        daily_summary,
        CronTrigger(hour=17, minute=0, timezone="America/New_York"),
    )
    scheduler.start()

    while True:
        try:
            if not is_market_open():
                logger.info("Market closed — sleeping 30 min")
                await asyncio.sleep(60 * 30)
                continue

            logger.info("=== Trading cycle — %s ===", datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"))

            # --- Per-symbol signal + decision ---
            for symbol in SYMBOLS:
                try:
                    decision = should_trade(symbol)
                    portfolio = load_portfolio()
                    action = decision["action"]
                    price = decision["price"]
                    reason = decision["reason"]
                    sentiment = decision.get("sentiment", 0.5)
                    signal_data = decision.get("signal_data", {})
                    indicators = signal_data.get("indicators", {})

                    if action == "BUY" and symbol not in portfolio["positions"]:
                        if portfolio["cash"] >= RISK_PER_TRADE:
                            trade = buy(symbol, price, amount=RISK_PER_TRADE, reason=reason)
                            if trade:
                                send_buy_alert(
                                    symbol=symbol,
                                    price=price,
                                    amount=RISK_PER_TRADE,
                                    reason=reason,
                                    sentiment_score=sentiment,
                                )

                    elif action == "SELL" and symbol in portfolio["positions"]:
                        trade = sell(symbol, price, reason=reason)
                        if trade:
                            send_sell_alert(
                                symbol=symbol,
                                price=price,
                                pnl=trade.get("pnl", 0.0),
                                reason=reason,
                            )

                except Exception as exc:
                    logger.error("[%s] Symbol error: %s", symbol, exc, exc_info=True)
                    send_error(f"[{symbol}] Erreur dans la boucle principale:\n{exc}")

            # --- Stop-loss / Take-profit check ---
            portfolio = load_portfolio()
            for held_symbol, pos in list(portfolio["positions"].items()):
                try:
                    current = get_current_price(held_symbol)
                    if current is None:
                        continue

                    if check_stop_loss(held_symbol, current):
                        trade = sell(held_symbol, current, reason="Stop-loss -5% déclenché")
                        if trade:
                            send_sell_alert(
                                symbol=held_symbol,
                                price=current,
                                pnl=trade.get("pnl", 0.0),
                                reason="Stop-loss -5% déclenché",
                            )

                    elif check_take_profit(held_symbol, current):
                        trade = sell(held_symbol, current, reason="Take-profit +8% atteint")
                        if trade:
                            send_sell_alert(
                                symbol=held_symbol,
                                price=current,
                                pnl=trade.get("pnl", 0.0),
                                reason="Take-profit +8% atteint",
                            )

                except Exception as exc:
                    logger.error("[%s] Stop/TP check error: %s", held_symbol, exc, exc_info=True)

        except Exception as exc:
            logger.critical("Trading loop crash: %s", exc, exc_info=True)
            send_error(f"CRASH boucle principale:\n{exc}")

        await asyncio.sleep(CHECK_INTERVAL_MINUTES * 60)


# ---------------------------------------------------------------------------
# Dashboard thread
# ---------------------------------------------------------------------------

def _start_dashboard():
    """Run the FastAPI dashboard in a dedicated thread."""
    from dashboard.server import app

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="warning",
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Thread 1: FastAPI dashboard
    dashboard_thread = threading.Thread(target=_start_dashboard, daemon=True)
    dashboard_thread.start()
    logger.info("Dashboard started at http://localhost:8000")

    # Thread 2: async trading loop
    asyncio.run(run_bot())
