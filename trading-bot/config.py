import os
import logging
from dotenv import load_dotenv

load_dotenv()

# --- Trading parameters ---
DISCORD_WEBHOOK_URL: str = os.getenv("DISCORD_WEBHOOK_URL", "")
BUDGET_INITIAL: float = float(os.getenv("BUDGET_INITIAL", 5000))
RISK_PER_TRADE: float = float(os.getenv("RISK_PER_TRADE", 1000))
CHECK_INTERVAL_MINUTES: int = int(os.getenv("CHECK_INTERVAL_MINUTES", 5))
SYMBOLS: list[str] = [s.strip() for s in os.getenv("SYMBOLS", "AAPL,MSFT,NVDA,TSLA,AMZN,META,GOOGL,AMD,NFLX,PLTR").split(",")]

# --- File paths ---
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
PORTFOLIO_FILE = os.path.join(DATA_DIR, "portfolio.json")
TRADES_FILE = os.path.join(DATA_DIR, "trades.json")

# --- Thresholds ---
STOP_LOSS_THRESHOLD: float = -0.05   # -5%
TAKE_PROFIT_THRESHOLD: float = 0.08  # +8%

# --- Logging setup ---
LOG_FORMAT = "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    datefmt=LOG_DATE_FORMAT,
    handlers=[
        logging.StreamHandler(),
    ],
)
