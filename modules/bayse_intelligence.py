"""
modules/bayse_intelligence.py
─────────────────────────────
Intelligence Module — Bayse Markets API
Fetches the probability score for a binary event (e.g. "Will Gold hit $2500?").
Falls back to deterministic mock data when the API key is not configured.
"""

import os
import random
import time
import logging
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

BAYSE_API_KEY = os.getenv("BAYSE_API_KEY", "")
BAYSE_BASE_URL = os.getenv("BAYSE_BASE_URL", "https://api.bayse.io/v1")

# Pre-defined mock events per asset (used when no real key is present)
MOCK_EVENTS: dict[str, dict] = {
    "XAUUSD": {
        "slug": "gold-hits-2500-q2-2026",
        "label": "Gold > $2,500 by Q2 2026",
        "base_prob": 0.62,
    },
    "TSLA": {
        "slug": "tsla-beats-earnings-q2-2026",
        "label": "TSLA beats Q2 2026 earnings",
        "base_prob": 0.54,
    },
    "BTCUSD": {
        "slug": "btc-hits-100k-2026",
        "label": "BTC reaches $100k in 2026",
        "base_prob": 0.71,
    },
    "NVDA": {
        "slug": "nvda-beats-earnings-q2-2026",
        "label": "NVDA beats Q2 2026 earnings",
        "base_prob": 0.82,
    },
    "AAPL": {
        "slug": "aapl-ai-adoption-q2-2026",
        "label": "AAPL hits AI integration milestones",
        "base_prob": 0.45,
    },
    "SPY": {
        "slug": "spy-hits-6000-2026",
        "label": "SPY breaks $6000 by 2026",
        "base_prob": 0.58,
    },
}


def _mock_probability(asset: str) -> tuple[float, str]:
    """Return a gently drifting mock probability for the asset."""
    meta = MOCK_EVENTS.get(asset, {"base_prob": 0.50, "label": "Unknown event"})
    # Add small realistic drift so the gauge feels live
    noise = random.gauss(0, 0.02)
    prob = max(0.05, min(0.95, meta["base_prob"] + noise))
    return round(prob, 4), meta["label"]


def get_bayse_sentiment(asset: str) -> dict:
    """
    Returns:
        {
          "probability": float,      # 0.0 – 1.0
          "event_label": str,
          "source": "live" | "mock",
          "latency_ms": int,
        }
    """
    t0 = time.perf_counter()

    if not BAYSE_API_KEY or BAYSE_API_KEY.startswith("your_"):
        prob, label = _mock_probability(asset)
        return {
            "probability": prob,
            "event_label": label,
            "source": "mock",
            "latency_ms": int((time.perf_counter() - t0) * 1000),
        }

    # ── Live API path ───────────────────────────────────────────────────────
    slug = MOCK_EVENTS.get(asset, {}).get("slug", asset.lower())
    try:
        resp = requests.get(
            f"{BAYSE_BASE_URL}/events/{slug}",
            headers={"Authorization": f"Bearer {BAYSE_API_KEY}"},
            timeout=5,
        )
        resp.raise_for_status()
        data = resp.json()
        prob = float(data.get("probability", 0.5))
        label = data.get("name", slug)
        source = "live"
    except Exception as exc:
        logger.warning("Bayse API error (%s) — falling back to mock.", exc)
        prob, label = _mock_probability(asset)
        source = "mock-fallback"

    return {
        "probability": prob,
        "event_label": label,
        "source": source,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
    }
