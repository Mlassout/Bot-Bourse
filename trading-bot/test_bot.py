"""
Route Bot — Unit tests.
Run with: python -m pytest test_bot.py -v
"""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Helper: synthetic OHLCV DataFrame
# ---------------------------------------------------------------------------

def make_ohlcv(n: int = 100, start_price: float = 100.0, seed: int = 42) -> pd.DataFrame:
    """Generate a reproducible synthetic OHLCV DataFrame."""
    rng = np.random.default_rng(seed)
    closes = start_price + np.cumsum(rng.normal(0, 1, n))
    closes = np.clip(closes, 1, None)
    highs = closes * rng.uniform(1.00, 1.02, n)
    lows = closes * rng.uniform(0.98, 1.00, n)
    opens = lows + (highs - lows) * rng.uniform(0, 1, n)
    volumes = rng.integers(1_000_000, 10_000_000, n).astype(float)
    df = pd.DataFrame({
        "Open": opens,
        "High": highs,
        "Low": lows,
        "Close": closes,
        "Volume": volumes,
    })
    return df


# ---------------------------------------------------------------------------
# Phase 2 — Strategy tests
# ---------------------------------------------------------------------------

class TestCalculateIndicators(unittest.TestCase):

    def setUp(self):
        self.df = make_ohlcv(n=100)

    def test_columns_present(self):
        from bot.strategy import calculate_indicators
        result = calculate_indicators(self.df)
        for col in ("sma20", "sma50", "rsi", "macd", "macd_signal", "bb_upper", "bb_lower"):
            self.assertIn(col, result.columns, f"Missing column: {col}")

    def test_sma20_length(self):
        from bot.strategy import calculate_indicators
        result = calculate_indicators(self.df)
        # First 19 rows should be NaN for SMA20
        self.assertTrue(result["sma20"].iloc[:19].isna().all())

    def test_rsi_range(self):
        from bot.strategy import calculate_indicators
        result = calculate_indicators(self.df).dropna()
        self.assertTrue((result["rsi"] >= 0).all() and (result["rsi"] <= 100).all())

    def test_bb_upper_above_lower(self):
        from bot.strategy import calculate_indicators
        result = calculate_indicators(self.df).dropna()
        self.assertTrue((result["bb_upper"] >= result["bb_lower"]).all())


# ---------------------------------------------------------------------------
# Phase 4b — Portfolio tests
# ---------------------------------------------------------------------------

class TestPortfolio(unittest.TestCase):

    def setUp(self):
        """Use a temp directory so tests don't pollute real data files."""
        self.tmpdir = tempfile.mkdtemp()
        self.portfolio_file = os.path.join(self.tmpdir, "portfolio.json")
        self.trades_file = os.path.join(self.tmpdir, "trades.json")

        # Patch config paths
        import config as cfg
        cfg.PORTFOLIO_FILE = self.portfolio_file
        cfg.TRADES_FILE = self.trades_file
        cfg.DATA_DIR = self.tmpdir
        cfg.BUDGET_INITIAL = 5000.0
        cfg.RISK_PER_TRADE = 1000.0
        cfg.STOP_LOSS_THRESHOLD = -0.05
        cfg.TAKE_PROFIT_THRESHOLD = 0.08

    def test_buy_creates_position(self):
        from bot.portfolio import buy, load_portfolio
        trade = buy("AAPL", price=200.0, amount=1000.0)
        self.assertEqual(trade["action"], "BUY")
        portfolio = load_portfolio()
        self.assertIn("AAPL", portfolio["positions"])
        self.assertAlmostEqual(portfolio["positions"]["AAPL"]["shares"], 5.0, places=4)
        self.assertAlmostEqual(portfolio["cash"], 4000.0, places=2)

    def test_sell_closes_position(self):
        from bot.portfolio import buy, load_portfolio, sell
        buy("AAPL", price=200.0, amount=1000.0)
        trade = sell("AAPL", price=216.0)  # +8%
        self.assertEqual(trade["action"], "SELL")
        portfolio = load_portfolio()
        self.assertNotIn("AAPL", portfolio["positions"])
        self.assertAlmostEqual(trade["pnl"], 80.0, delta=1.0)

    def test_check_stop_loss_triggered(self):
        from bot.portfolio import buy, check_stop_loss
        buy("AAPL", price=200.0, amount=1000.0)
        # -5% → exactly at threshold
        self.assertTrue(check_stop_loss("AAPL", current_price=190.0))

    def test_check_stop_loss_not_triggered(self):
        from bot.portfolio import buy, check_stop_loss
        buy("AAPL", price=200.0, amount=1000.0)
        # -2% — should NOT trigger
        self.assertFalse(check_stop_loss("AAPL", current_price=196.0))

    def test_check_take_profit_triggered(self):
        from bot.portfolio import buy, check_take_profit
        buy("AAPL", price=200.0, amount=1000.0)
        # +8% → exactly at threshold
        self.assertTrue(check_take_profit("AAPL", current_price=216.0))

    def test_check_take_profit_not_triggered(self):
        from bot.portfolio import buy, check_take_profit
        buy("AAPL", price=200.0, amount=1000.0)
        # +3% — should NOT trigger
        self.assertFalse(check_take_profit("AAPL", current_price=206.0))

    def test_no_double_buy(self):
        from bot.portfolio import buy
        buy("AAPL", price=200.0, amount=1000.0)
        result = buy("AAPL", price=200.0, amount=1000.0)
        self.assertEqual(result, {})

    def test_insufficient_cash(self):
        from bot.portfolio import buy, save_portfolio, load_portfolio
        portfolio = load_portfolio()
        portfolio["cash"] = 50.0
        save_portfolio(portfolio)
        result = buy("MSFT", price=300.0, amount=1000.0)
        self.assertEqual(result, {})


# ---------------------------------------------------------------------------
# Phase 3 — Sentiment tests
# ---------------------------------------------------------------------------

class TestSentimentVader(unittest.TestCase):

    def test_positive_texts(self):
        from bot.sentiment import score_with_vader
        texts = [
            "Amazing earnings! Stock is going to the moon!",
            "Great quarter, bullish on this company.",
            "Incredible growth, buy buy buy!",
        ]
        score = score_with_vader(texts)
        self.assertGreater(score, 0.6, "Positive texts should score > 0.6")

    def test_negative_texts(self):
        from bot.sentiment import score_with_vader
        texts = [
            "This company is terrible, huge losses.",
            "Crash incoming, sell everything now.",
            "Worst quarter ever, disaster.",
        ]
        score = score_with_vader(texts)
        self.assertLess(score, 0.4, "Negative texts should score < 0.4")

    def test_empty_texts_returns_neutral(self):
        from bot.sentiment import score_with_vader
        score = score_with_vader([])
        self.assertEqual(score, 0.5)

    def test_score_in_range(self):
        from bot.sentiment import score_with_vader
        texts = ["The stock moved up slightly today.", "Market is uncertain."]
        score = score_with_vader(texts)
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)


class TestSentimentFallback(unittest.TestCase):

    def test_analyze_sentiment_fallback_empty_tweets(self):
        """When no tweets are found, analyze_sentiment should return 0.5."""
        from bot import sentiment as sent_module
        with patch.object(sent_module, "get_tweets", return_value=[]):
            from bot.sentiment import analyze_sentiment
            score = analyze_sentiment("FAKE")
            self.assertEqual(score, 0.5)

    def test_analyze_sentiment_fallback_on_error(self):
        """On unexpected error, analyze_sentiment should return 0.5."""
        from bot import sentiment as sent_module
        with patch.object(sent_module, "get_tweets", side_effect=RuntimeError("network error")):
            from bot.sentiment import analyze_sentiment
            score = analyze_sentiment("FAKE")
            self.assertEqual(score, 0.5)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    unittest.main(verbosity=2)
