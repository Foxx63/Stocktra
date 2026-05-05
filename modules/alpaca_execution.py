"""
modules/alpaca_execution.py
───────────────────────────
Execution Module — Alpaca Paper/Live Trading
Receives the caller's state dict (paper or live) and mutates it locally.
Falls back gracefully when API keys are not configured.
"""

import os
import uuid
import random
import logging
from datetime import datetime, timezone
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

ALPACA_API_KEY    = os.getenv("ALPACA_API_KEY", "")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY", "")

SYMBOL_MAP: dict[str, str] = {
    "XAUUSD": "XAUUSD",
    "TSLA":   "TSLA",
    "BTCUSD": "BTCUSD",
    "AAPL":   "AAPL",
    "NVDA":   "NVDA",
    "SPY":    "SPY",
    "AMZN":   "AMZN",
    "MSFT":   "MSFT",
    "META":   "META",
    "GOOGL":  "GOOGL",
}

# Reference prices (updated per-call with a random walk)
_BASE_PRICES: dict[str, float] = {
    "TSLA":   287.00,
    "AAPL":   195.50,
    "NVDA":   880.00,
    "SPY":    545.00,
    "AMZN":   198.00,
    "MSFT":   415.00,
    "META":   510.00,
    "GOOGL":  175.00,
    "XAUUSD": 2_480.00,
    "BTCUSD": 91_500.00,
}


def _is_configured() -> bool:
    return bool(
        ALPACA_API_KEY
        and not ALPACA_API_KEY.startswith("your_")
        and ALPACA_SECRET_KEY
        and not ALPACA_SECRET_KEY.startswith("your_")
    )


def get_price(symbol: str) -> float:
    """Return real price if configured, else mock."""
    if _is_configured():
        try:
            from alpaca.data.historical import StockHistoricalDataClient
            from alpaca.data.requests import StockLatestQuoteRequest
            client = StockHistoricalDataClient(ALPACA_API_KEY, ALPACA_SECRET_KEY)
            req = StockLatestQuoteRequest(symbol_or_symbols=SYMBOL_MAP.get(symbol, symbol))
            res = client.get_stock_latest_quote(req)
            return round(res[SYMBOL_MAP.get(symbol, symbol)].ask_price, 2)
        except Exception as e:
            logger.warning("Alpaca data fetch failed, using mock: %s", e)

    base = _BASE_PRICES.get(symbol, 100.0)
    price = round(base * (1 + random.gauss(0, 0.003)), 2)
    _BASE_PRICES[symbol] = price   # persist walk
    return price


def get_account_info(state: dict) -> dict:
    """
    Recalculate portfolio value from state and return summary.
    state: the user's paper or live dict from auth.get_state().
    """
    positions_value = sum(
        pos["qty"] * get_price(sym)
        for sym, pos in state["positions"].items()
        if pos["qty"] > 0
    )
    state["portfolio_value"] = round(state["cash"] + positions_value, 2)
    return {
        "portfolio_value": state["portfolio_value"],
        "daily_pnl":       round(state["daily_pnl"], 2),
        "cash":            round(state["cash"], 2),
    }


def execute_trade(
    symbol: str,
    side: str,              # "BUY" | "SELL"
    conviction: float,
    risk_tolerance: float = 0.5,
    manual_override: bool = False,
    state: dict | None = None,
    qty_override: float | None = None,
) -> dict:
    """
    Execute a market order against the given state dict.

    Returns a result dict with keys:
      executed, order_id, symbol, side, qty, price, conviction, reason, timestamp, source
    """
    THRESHOLD = 0.60
    timestamp = datetime.now(timezone.utc).isoformat()

    if state is None:
        return _blocked("No portfolio state provided.", symbol, side, 0, 0, conviction, timestamp)

    if not manual_override and conviction < THRESHOLD:
        return _blocked(
            f"Conviction {conviction:.2%} below threshold {THRESHOLD:.0%}",
            symbol, side, 0, 0, conviction, timestamp,
        )

    price = get_price(symbol)

    # Position sizing
    if qty_override is not None:
        qty = qty_override
        if side == "BUY" and qty * price > state["cash"]:
            qty = state["cash"] / price
    else:
        trade_value = min(
            state["portfolio_value"] * 0.10 * risk_tolerance * conviction,
            state["cash"] if side == "BUY" else 999_999,
        )
        qty = round(trade_value / price, 4) if price > 0 else 0

    if side == "SELL":
        held = state["positions"].get(symbol, {}).get("qty", 0)
        qty = min(qty, held)

    if qty <= 0:
        msg = "Insufficient cash." if side == "BUY" else "No position to sell."
        return _blocked(msg, symbol, side, qty, price, conviction, timestamp)

    order_id = str(uuid.uuid4())[:8].upper()
    cost = qty * price

    # Mutate state
    if side == "BUY":
        state["cash"] -= cost
        pos = state["positions"].setdefault(symbol, {"qty": 0, "avg_entry": 0.0})
        pos["avg_entry"] = (pos["avg_entry"] * pos["qty"] + price * qty) / (pos["qty"] + qty)
        pos["qty"] = round(pos["qty"] + qty, 4)
        state["daily_pnl"] -= 0  # net zero until sell
    else:
        state["cash"] += cost
        pos = state["positions"].get(symbol, {"qty": 0, "avg_entry": 0.0})
        gain = (price - pos.get("avg_entry", price)) * qty
        state["daily_pnl"] = round(state["daily_pnl"] + gain, 2)
        pos["qty"] = round(max(0, pos["qty"] - qty), 4)
        state["positions"][symbol] = pos

    state["orders"].append({
        "order_id": order_id, "symbol": symbol, "side": side,
        "qty": qty, "price": price, "timestamp": timestamp,
    })
    state["portfolio_value"] = round(
        state["cash"] + sum(
            p["qty"] * get_price(s) for s, p in state["positions"].items() if p["qty"] > 0
        ), 2,
    )

    # Optionally submit to Alpaca if configured
    source = "mock"
    if _is_configured():
        try:
            from alpaca.trading.client import TradingClient          # type: ignore
            from alpaca.trading.requests import MarketOrderRequest   # type: ignore
            from alpaca.trading.enums import OrderSide, TimeInForce  # type: ignore
            client = TradingClient(api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY, paper=True)
            req = MarketOrderRequest(
                symbol=SYMBOL_MAP.get(symbol, symbol),
                qty=qty,
                side=OrderSide.BUY if side == "BUY" else OrderSide.SELL,
                time_in_force=TimeInForce.DAY,
            )
            client.submit_order(req)
            source = "alpaca"
        except Exception as exc:
            logger.warning("Alpaca submit failed (using mock): %s", exc)

    return {
        "executed":  True,
        "order_id":  order_id,
        "symbol":    symbol,
        "side":      side,
        "qty":       qty,
        "price":     price,
        "conviction": conviction,
        "reason":    f"{'Manual' if manual_override else 'Auto'} trade — conviction {conviction:.2%}",
        "timestamp": timestamp,
        "source":    source,
    }


def _blocked(reason, symbol, side, qty, price, conviction, timestamp):
    return {
        "executed":  False,
        "order_id":  None,
        "symbol":    symbol,
        "side":      side,
        "qty":       qty,
        "price":     price,
        "conviction": conviction,
        "reason":    reason,
        "timestamp": timestamp,
        "source":    "blocked",
    }
