"""
modules/sentiment_engine.py
───────────────────────────
Sentiment Module — News / Social Sentiment
Scans recent headlines for the target asset and returns a polarity score.
Uses NewsAPI when a key is configured, otherwise falls back to seeded mock
headlines with TextBlob analysis to keep the output realistic.
"""

import os
import random
import time
import logging
import requests
from textblob import TextBlob
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
NEWS_ENDPOINT = "https://newsapi.org/v2/everything"

# ── Mock headline pools per asset ───────────────────────────────────────────
MOCK_HEADLINES: dict[str, list[str]] = {
    "XAUUSD": [
        "Gold surges as Fed signals rate pause amid recession fears",
        "Investors flock to safe-haven gold amid geopolitical tensions",
        "Gold retreats from recent highs on stronger-than-expected jobs data",
        "Central banks accelerate gold reserves build-up in 2026",
        "Gold slips as dollar strengthens on hawkish Fed comments",
        "Analysts upgrade gold target to $2,800 citing inflation hedge demand",
    ],
    "TSLA": [
        "Tesla delivers record Q1 vehicles beating analyst estimates",
        "Tesla faces recall over autopilot software concerns",
        "Elon Musk hints at $25k Tesla model release timeline",
        "Tesla energy storage deployments hit all-time high",
        "Tesla stock under pressure as EV competition intensifies in China",
        "Institutional investors increase Tesla positions ahead of earnings",
    ],
    "BTCUSD": [
        "Bitcoin breaks $90k resistance as ETF inflows surge",
        "SEC approves new spot Bitcoin ETF products for retail investors",
        "Bitcoin network hash rate reaches all-time high",
        "Crypto markets rally as macro conditions improve",
        "Bitcoin selling pressure mounts as miners liquidate holdings",
        "Institutional adoption of Bitcoin accelerates in 2026",
    ],
}

SEARCH_KEYWORDS: dict[str, str] = {
    "XAUUSD": "gold price",
    "TSLA": "Tesla stock TSLA",
    "BTCUSD": "Bitcoin BTC crypto",
}


def _analyse_headlines(headlines: list[str]) -> float:
    """Return mean TextBlob polarity across headlines, range [-1, 1]."""
    if not headlines:
        return 0.0
    scores = [TextBlob(h).sentiment.polarity for h in headlines]
    return round(sum(scores) / len(scores), 4)


def _mock_sentiment(asset: str) -> tuple[float, list[str]]:
    pool = MOCK_HEADLINES.get(asset, ["Market conditions remain stable."])
    # Pick 3-4 headlines with slight weighted randomness per call
    sample = random.choices(pool, k=min(4, len(pool)))
    polarity = _analyse_headlines(sample)
    # Add small noise so gauge never looks static
    polarity = max(-1.0, min(1.0, polarity + random.gauss(0, 0.05)))
    return round(polarity, 4), sample


def get_news_sentiment(asset: str) -> dict:
    """
    Returns:
        {
          "polarity": float,          # -1.0 to +1.0
          "headlines": list[str],
          "article_count": int,
          "source": "live" | "mock",
          "latency_ms": int,
        }
    """
    t0 = time.perf_counter()
    keyword = SEARCH_KEYWORDS.get(asset, asset)

    if not NEWS_API_KEY or NEWS_API_KEY.startswith("your_"):
        polarity, headlines = _mock_sentiment(asset)
        return {
            "polarity": polarity,
            "headlines": headlines,
            "article_count": len(headlines),
            "source": "mock",
            "latency_ms": int((time.perf_counter() - t0) * 1000),
        }

    # ── Live NewsAPI path ───────────────────────────────────────────────────
    try:
        resp = requests.get(
            NEWS_ENDPOINT,
            params={
                "q": keyword,
                "pageSize": 10,
                "sortBy": "publishedAt",
                "language": "en",
                "apiKey": NEWS_API_KEY,
            },
            timeout=6,
        )
        resp.raise_for_status()
        articles = resp.json().get("articles", [])
        headlines = [a["title"] for a in articles if a.get("title")]
        polarity = _analyse_headlines(headlines)
        source = "live"
    except Exception as exc:
        logger.warning("NewsAPI error (%s) — falling back to mock.", exc)
        polarity, headlines = _mock_sentiment(asset)
        source = "mock-fallback"

    return {
        "polarity": round(polarity, 4),
        "headlines": headlines[:6],
        "article_count": len(headlines),
        "source": source,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }
