"""
Phase 4b — Virtual portfolio management (JSON-persisted).
"""

import json
import logging
import os
from datetime import datetime, UTC

from config import (
    PORTFOLIO_FILE,
    TRADES_FILE,
    BUDGET_INITIAL,
    RISK_PER_TRADE,
    STOP_LOSS_THRESHOLD,
    TAKE_PROFIT_THRESHOLD,
    DATA_DIR,
)

logger = logging.getLogger("portfolio")

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------

def _default_portfolio() -> dict:
    return {
        "cash": BUDGET_INITIAL,
        "positions": {},
        "total_trades": 0,
        "total_pnl": 0.0,
    }


def load_portfolio() -> dict:
    """Load portfolio from JSON file, creating it if absent."""
    if not os.path.exists(PORTFOLIO_FILE):
        portfolio = _default_portfolio()
        save_portfolio(portfolio)
        return portfolio
    try:
        with open(PORTFOLIO_FILE, "r") as f:
            return json.load(f)
    except Exception as exc:
        logger.error("load_portfolio error: %s", exc)
        return _default_portfolio()


def save_portfolio(portfolio: dict) -> None:
    """Persist portfolio to JSON."""
    try:
        with open(PORTFOLIO_FILE, "w") as f:
            json.dump(portfolio, f, indent=2)
    except Exception as exc:
        logger.error("save_portfolio error: %s", exc)


def _load_trades() -> list:
    if not os.path.exists(TRADES_FILE):
        return []
    try:
        with open(TRADES_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return []


def _save_trades(trades: list) -> None:
    try:
        with open(TRADES_FILE, "w") as f:
            json.dump(trades, f, indent=2)
    except Exception as exc:
        logger.error("_save_trades error: %s", exc)


def _append_trade(trade: dict) -> None:
    trades = _load_trades()
    trades.append(trade)
    _save_trades(trades)


# ---------------------------------------------------------------------------
# Trading operations
# ---------------------------------------------------------------------------

def buy(symbol: str, price: float, amount: float = None, reason: str = "") -> dict:
    """
    Open a long position for `symbol`.

    Args:
        symbol: Ticker symbol.
        price:  Current market price.
        amount: Amount in dollars to invest (defaults to RISK_PER_TRADE).
        reason: Human-readable reason for the trade.

    Returns:
        Trade record dict, or {} on failure.
    """
    if amount is None:
        amount = RISK_PER_TRADE

    portfolio = load_portfolio()

    if symbol in portfolio["positions"]:
        logger.warning("[%s] Already in position — skipping BUY", symbol)
        return {}

    if portfolio["cash"] < amount:
        logger.warning("[%s] Insufficient cash (%.2f < %.2f) — skipping BUY", symbol, portfolio["cash"], amount)
        return {}

    shares = round(amount / price, 6)
    portfolio["cash"] = round(portfolio["cash"] - amount, 2)
    portfolio["positions"][symbol] = {
        "shares": shares,
        "buy_price": round(price, 2),
        "invested": round(amount, 2),
        "timestamp": datetime.now(UTC).isoformat(),
    }
    portfolio["total_trades"] += 1
    save_portfolio(portfolio)

    trade = {
        "timestamp": datetime.now(UTC).isoformat(),
        "symbol": symbol,
        "action": "BUY",
        "price": round(price, 2),
        "shares": shares,
        "amount": round(amount, 2),
        "pnl": None,
        "reason": reason,
    }
    _append_trade(trade)
    logger.info("[%s] BUY %.6f shares @ %.2f | Invested: %.2f | Cash left: %.2f", symbol, shares, price, amount, portfolio["cash"])
    return trade


def sell(symbol: str, price: float, reason: str = "") -> dict:
    """
    Close the position for `symbol`.

    Returns:
        Trade record dict with pnl, or {} if no position.
    """
    portfolio = load_portfolio()

    if symbol not in portfolio["positions"]:
        logger.warning("[%s] No open position — skipping SELL", symbol)
        return {}

    pos = portfolio["positions"][symbol]
    shares = pos["shares"]
    buy_price = pos["buy_price"]
    invested = pos["invested"]

    proceeds = round(shares * price, 2)
    pnl = round(proceeds - invested, 2)
    pnl_pct = round((pnl / invested) * 100, 2)

    portfolio["cash"] = round(portfolio["cash"] + proceeds, 2)
    portfolio["total_pnl"] = round(portfolio["total_pnl"] + pnl, 2)
    portfolio["total_trades"] += 1
    del portfolio["positions"][symbol]
    save_portfolio(portfolio)

    trade = {
        "timestamp": datetime.now(UTC).isoformat(),
        "symbol": symbol,
        "action": "SELL",
        "price": round(price, 2),
        "shares": shares,
        "amount": proceeds,
        "pnl": pnl,
        "pnl_pct": pnl_pct,
        "reason": reason,
    }
    _append_trade(trade)
    logger.info("[%s] SELL %.6f shares @ %.2f | PnL: %.2f (%.2f%%) | Cash: %.2f", symbol, shares, price, pnl, pnl_pct, portfolio["cash"])
    return trade


# ---------------------------------------------------------------------------
# Risk management
# ---------------------------------------------------------------------------

def check_stop_loss(symbol: str, current_price: float) -> bool:
    """Return True if the position has hit the stop-loss threshold (-5%)."""
    portfolio = load_portfolio()
    pos = portfolio["positions"].get(symbol)
    if pos is None:
        return False
    change_pct = (current_price - pos["buy_price"]) / pos["buy_price"]
    triggered = change_pct <= STOP_LOSS_THRESHOLD
    if triggered:
        logger.info("[%s] STOP-LOSS triggered: %.2f%% (threshold: %.2f%%)", symbol, change_pct * 100, STOP_LOSS_THRESHOLD * 100)
    return triggered


def check_take_profit(symbol: str, current_price: float) -> bool:
    """Return True if the position has hit the take-profit threshold (+8%)."""
    portfolio = load_portfolio()
    pos = portfolio["positions"].get(symbol)
    if pos is None:
        return False
    change_pct = (current_price - pos["buy_price"]) / pos["buy_price"]
    triggered = change_pct >= TAKE_PROFIT_THRESHOLD
    if triggered:
        logger.info("[%s] TAKE-PROFIT triggered: %.2f%% (threshold: %.2f%%)", symbol, change_pct * 100, TAKE_PROFIT_THRESHOLD * 100)
    return triggered


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------

def get_summary() -> dict:
    """Return a summary dict of the current portfolio state."""
    portfolio = load_portfolio()
    positions_count = len(portfolio["positions"])
    return {
        "cash": portfolio["cash"],
        "total_pnl": portfolio["total_pnl"],
        "total_trades": portfolio["total_trades"],
        "positions_count": positions_count,
        "positions": portfolio["positions"],
        "budget_initial": BUDGET_INITIAL,
    }
