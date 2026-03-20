"""
Phase 3 — Sentiment analysis via VADER (local) + FinBERT (Hugging Face).
Zero API keys required.
"""

import logging
from functools import lru_cache

logger = logging.getLogger("sentiment")

# ---------------------------------------------------------------------------
# Lazy singletons
# ---------------------------------------------------------------------------

_vader_analyzer = None
_finbert_pipeline = None


def _get_vader():
    global _vader_analyzer
    if _vader_analyzer is None:
        from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
        _vader_analyzer = SentimentIntensityAnalyzer()
        logger.info("VADER analyzer loaded")
    return _vader_analyzer


def _get_finbert():
    global _finbert_pipeline
    if _finbert_pipeline is None:
        try:
            from transformers import pipeline
            logger.info("Loading FinBERT model (ProsusAI/finbert) — first run may download ~420 MB…")
            _finbert_pipeline = pipeline(
                "text-classification",
                model="ProsusAI/finbert",
                top_k=None,
                truncation=True,
                max_length=512,
            )
            logger.info("FinBERT model loaded successfully")
        except Exception as exc:
            logger.error("Failed to load FinBERT: %s", exc)
            _finbert_pipeline = None
    return _finbert_pipeline


# ---------------------------------------------------------------------------
# Tweet scraping
# ---------------------------------------------------------------------------

def get_tweets(symbol: str, max_tweets: int = 20) -> list[str]:
    """
    Scrape recent tweets mentioning $SYMBOL via ntscraper.
    Returns list of tweet texts, or [] on failure / insufficient results.
    """
    try:
        from ntscraper import Nitter
        scraper = Nitter(log_level=0, skip_instance_check=False)
        query = f"${symbol}"
        tweets_data = scraper.get_tweets(query, mode="term", number=max_tweets)

        texts: list[str] = []
        if tweets_data and "tweets" in tweets_data:
            for tweet in tweets_data["tweets"]:
                text = tweet.get("text", "").strip()
                if text:
                    texts.append(text)

        if len(texts) < 5:
            logger.warning("[%s] Only %d tweets scraped — returning empty list", symbol, len(texts))
            return []

        logger.info("[%s] Scraped %d tweets", symbol, len(texts))
        return texts[:max_tweets]

    except Exception as exc:
        logger.error("[%s] get_tweets error: %s", symbol, exc)
        return []


# ---------------------------------------------------------------------------
# VADER scoring
# ---------------------------------------------------------------------------

def score_with_vader(texts: list[str]) -> float:
    """
    Score a list of texts with VADER.
    Returns a float in [0.0, 1.0] (0=very negative, 1=very positive).
    """
    if not texts:
        return 0.5

    analyzer = _get_vader()
    compounds = []
    for text in texts:
        try:
            score = analyzer.polarity_scores(text)["compound"]
            compounds.append(score)
        except Exception:
            pass

    if not compounds:
        return 0.5

    avg = sum(compounds) / len(compounds)
    normalized = (avg + 1) / 2  # [-1,1] → [0,1]
    return round(normalized, 4)


# ---------------------------------------------------------------------------
# FinBERT scoring
# ---------------------------------------------------------------------------

_LABEL_MAP = {
    "positive": 1.0,
    "neutral": 0.5,
    "negative": 0.0,
}


def score_with_finbert(texts: list[str]) -> float:
    """
    Score a list of texts with FinBERT.
    Returns a float in [0.0, 1.0].
    """
    if not texts:
        return 0.5

    finbert = _get_finbert()
    if finbert is None:
        logger.warning("FinBERT unavailable — returning neutral score 0.5")
        return 0.5

    # Truncate texts to avoid token limit issues
    truncated = [t[:1500] for t in texts]

    try:
        results = finbert(truncated, batch_size=8)
        weighted_scores = []
        for result in results:
            # result is a list of {"label": ..., "score": ...} dicts
            if isinstance(result, list):
                score = 0.0
                for item in result:
                    label = item["label"].lower()
                    confidence = item["score"]
                    score += _LABEL_MAP.get(label, 0.5) * confidence
                weighted_scores.append(score)
            elif isinstance(result, dict):
                label = result["label"].lower()
                confidence = result["score"]
                weighted_scores.append(_LABEL_MAP.get(label, 0.5) * confidence)

        if not weighted_scores:
            return 0.5

        avg = sum(weighted_scores) / len(weighted_scores)
        return round(avg, 4)

    except Exception as exc:
        logger.error("score_with_finbert error: %s", exc)
        return 0.5


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def analyze_sentiment(symbol: str) -> float:
    """
    Compute combined sentiment score for a ticker symbol.

    Returns:
        float in [0.0, 1.0]:
            0.0 = total panic / very negative
            0.5 = neutral
            1.0 = euphoria / very positive
    """
    try:
        texts = get_tweets(symbol)
    except Exception as exc:
        logger.error("[%s] get_tweets raised: %s", symbol, exc)
        return 0.5

    if not texts:
        logger.info("[SENTIMENT] %s -> No tweets — returning neutral 0.5", symbol)
        return 0.5

    try:
        score_vader = score_with_vader(texts)
        score_finbert = score_with_finbert(texts)

        # 40% VADER + 60% FinBERT
        final = round(0.4 * score_vader + 0.6 * score_finbert, 2)

        logger.info(
            "[SENTIMENT] %s -> VADER=%.2f | FinBERT=%.2f | Final=%.2f",
            symbol, score_vader, score_finbert, final,
        )
        return final

    except Exception as exc:
        logger.error("[%s] analyze_sentiment error: %s", symbol, exc)
        return 0.5
