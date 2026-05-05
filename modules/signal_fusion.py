"""
modules/signal_fusion.py
────────────────────────
Signal Fusion Engine
Combines Bayse probability + News polarity into a single conviction score
and generates a directional trade recommendation.
"""

from __future__ import annotations
from dataclasses import dataclass


@dataclass
class ConvictionResult:
    conviction: float          # 0.0 – 1.0
    direction: str             # "BUY" | "SELL" | "HOLD"
    bayse_weight: float
    sentiment_weight: float
    bayse_prob: float
    news_polarity: float
    reasoning: str


def fuse_signals(
    bayse_prob: float,
    news_polarity: float,
    bayse_weight: float = 0.60,
    sentiment_weight: float = 0.40,
) -> ConvictionResult:
    """
    Fuse Bayse probability (0-1) and news polarity (-1 to +1) into a
    single conviction score and a directional call.

    Bayse probability is interpreted directly (>0.5 = bullish).
    News polarity is normalised from [-1,1] → [0,1] before weighting.

    Returns:
        ConvictionResult with conviction in [0, 1] and a BUY/SELL/HOLD call.
    """
    # Normalise polarity to [0, 1]
    polarity_norm = (news_polarity + 1.0) / 2.0

    # Weighted average
    raw = bayse_weight * bayse_prob + sentiment_weight * polarity_norm
    conviction = round(max(0.0, min(1.0, raw)), 4)

    # Directional logic
    if conviction >= 0.65:
        direction = "BUY"
        reasoning = (
            f"Strong bullish conviction ({conviction:.0%}). "
            f"Bayse probability {bayse_prob:.0%} + "
            f"sentiment {news_polarity:+.2f} align. Initiating long position."
        )
    elif conviction <= 0.35:
        direction = "SELL"
        reasoning = (
            f"Bearish conviction ({conviction:.0%}). "
            f"Bayse probability {bayse_prob:.0%} below neutral. "
            f"Negative sentiment {news_polarity:+.2f} confirms bearish bias."
        )
    else:
        direction = "HOLD"
        reasoning = (
            f"Mixed signals ({conviction:.0%} conviction). "
            f"Bayse {bayse_prob:.0%} / sentiment {news_polarity:+.2f} — "
            f"insufficient edge to trade. Standing by."
        )

    return ConvictionResult(
        conviction=conviction,
        direction=direction,
        bayse_weight=bayse_weight,
        sentiment_weight=sentiment_weight,
        bayse_prob=bayse_prob,
        news_polarity=news_polarity,
        reasoning=reasoning,
    )
