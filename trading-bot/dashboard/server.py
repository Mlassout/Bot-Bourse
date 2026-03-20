"""
Phase 6 — FastAPI dashboard server with WebSocket real-time updates.
"""

import asyncio
import json
import logging
import os
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from bot.portfolio import load_portfolio, get_summary
from bot.strategy import generate_signal
from config import SYMBOLS

logger = logging.getLogger("dashboard")

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

app = FastAPI(title="Route Bot Dashboard")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# In-memory signal cache shared across WS connections
_latest_signals: list[dict] = []
_connected_clients: list[WebSocket] = []


# ---------------------------------------------------------------------------
# HTTP routes
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


@app.get("/api/portfolio")
async def api_portfolio():
    return get_summary()


@app.get("/api/trades")
async def api_trades():
    from config import TRADES_FILE
    if not os.path.exists(TRADES_FILE):
        return []
    with open(TRADES_FILE, "r") as f:
        return json.load(f)


@app.get("/api/signals")
async def api_signals():
    return _latest_signals[-10:]


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    _connected_clients.append(websocket)
    logger.info("WebSocket client connected (%d total)", len(_connected_clients))
    try:
        while True:
            # Keep connection alive — actual pushes come from the broadcast task
            await asyncio.sleep(30)
    except WebSocketDisconnect:
        pass
    finally:
        _connected_clients.remove(websocket)
        logger.info("WebSocket client disconnected (%d remaining)", len(_connected_clients))


async def broadcast(data: dict) -> None:
    """Push a JSON payload to all connected WebSocket clients."""
    dead = []
    for ws in _connected_clients:
        try:
            await ws.send_json(data)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _connected_clients.remove(ws)


# ---------------------------------------------------------------------------
# Background update loop
# ---------------------------------------------------------------------------

async def _update_loop():
    """Refresh portfolio + signals every 10 seconds and broadcast to clients."""
    while True:
        try:
            portfolio = get_summary()

            # Refresh signals for all symbols (lightweight — uses cached yfinance data)
            signals = []
            for symbol in SYMBOLS:
                try:
                    sig = generate_signal(symbol)
                    signals.append(sig)
                except Exception as exc:
                    logger.warning("Signal error for %s: %s", symbol, exc)

            _latest_signals.clear()
            _latest_signals.extend(signals)

            payload = {
                "type": "update",
                "portfolio": portfolio,
                "signals": signals[-10:],
            }
            await broadcast(payload)
        except Exception as exc:
            logger.error("_update_loop error: %s", exc)

        await asyncio.sleep(10)


@app.on_event("startup")
async def startup_event():
    asyncio.create_task(_update_loop())
    logger.info("Dashboard update loop started")
