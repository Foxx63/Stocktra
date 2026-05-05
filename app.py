import time
import threading
import logging
from datetime import datetime, timezone

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from streamlit.runtime.scriptrunner import add_script_run_ctx

from modules.bayse_intelligence import get_bayse_sentiment
from modules.sentiment_engine import get_news_sentiment
from modules.signal_fusion import fuse_signals
from modules.alpaca_execution import execute_trade, get_account_info, get_price, SYMBOL_MAP
import modules.auth as auth

logging.basicConfig(level=logging.INFO)

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Stocktra | Trading App",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.stApp { background: #0a0e1a; color: #e2e8f0; }
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0d1224 0%, #0a0e1a 100%); border-right: 1px solid rgba(0,230,91,0.15); }
.metric-card { background: linear-gradient(135deg, rgba(15,23,42,0.9) 0%, rgba(17,25,50,0.9) 100%); border: 1px solid rgba(0,230,91,0.2); border-radius: 12px; padding: 20px 24px; backdrop-filter: blur(10px); }
.metric-label { font-size: 11px; font-weight: 600; letter-spacing: 1.5px; color: #64748b; text-transform: uppercase; margin-bottom: 6px; }
.metric-value { font-size: 28px; font-weight: 700; color: #e2e8f0; line-height: 1; }
.metric-value.positive { color: #00e65b; }
.metric-value.negative { color: #ef4444; }
.metric-sub { font-size: 12px; color: #64748b; margin-top: 4px; }
.section-header { font-size: 11px; font-weight: 600; letter-spacing: 2px; color: #00e65b; text-transform: uppercase; border-bottom: 1px solid rgba(0,230,91,0.2); padding-bottom: 8px; margin-bottom: 16px; margin-top: 8px; }
.stButton > button { background: linear-gradient(135deg, #00e65b, #00b347); color: white; border: none; border-radius: 8px; font-weight: 600; font-size: 13px; padding: 10px 20px; transition: all 0.2s ease; }
.stButton > button:hover { transform: translateY(-1px); box-shadow: 0 4px 15px rgba(0,230,91,0.4); }
.btn-sell > button { background: linear-gradient(135deg, #ef4444, #b91c1c) !important; box-shadow: none !important;}
.btn-buy > button { background: linear-gradient(135deg, #00e65b, #00b347) !important; }
h1, h2, h3 { color: #ffffff; }
.stTextInput > div > div > input { background-color: #0f172a; color: white; border: 1px solid #334155; }
.stNumberInput > div > div > input { background-color: #0f172a; color: white; border: 1px solid #334155; }
.top-balance { background: rgba(0,230,91,0.1); border: 1px solid rgba(0,230,91,0.3); border-radius: 20px; padding: 8px 16px; font-weight: 600; color: #00e65b; display: inline-block; }
</style>
""", unsafe_allow_html=True)

# ── State defaults ────────────────────────────────────────────────────────────
def _init_state():
    defaults = {
        "authenticated": False,
        "username": None,
        "live_trading": False,
        "current_page": "Market",
        "bot_running": False,
        "trade_log": [],
        "signal_history": [],
        "bot_thread": None,
        "stop_bot": False,
        "risk_tolerance": 0.5,
        "asset": "TSLA",
        "conviction": 0.5,
        "direction": "HOLD",
        "bayse_prob": 0.5,
        "news_polarity": 0.0,
        "headlines": [],
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

_init_state()

# ── Authentication ────────────────────────────────────────────────────────────
if not st.session_state["authenticated"]:
    st.markdown('<div style="margin-top: 10vh; text-align: center;"><h1><span style="color:#00e65b;">⚡ Stock</span>tra</h1><p style="color: #64748b;">Powered by Bayse Markets | Intelligent Signals & Execution</p></div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns([1, 2, 1])
    with c2:
        with st.form("auth_form"):
            st.markdown("<p style='text-align:center; color:#94a3b8; margin-bottom:20px;'>Enter a username and password to start trading.</p>", unsafe_allow_html=True)
            u = st.text_input("Username")
            p = st.text_input("Password", type="password")
            if st.form_submit_button("Enter App", use_container_width=True):
                if not u or not p:
                    st.error("Please enter a username and password.")
                else:
                    # Try to authenticate
                    ok, msg = auth.authenticate(u, p)
                    if ok:
                        st.session_state["authenticated"] = True
                        st.session_state["username"] = u.strip().lower()
                        st.rerun()
                    else:
                        # If failed, it might be a new user or wrong password
                        reg_ok, reg_msg = auth.register(u, p)
                        if reg_ok:
                            st.session_state["authenticated"] = True
                            st.session_state["username"] = u.strip().lower()
                            st.rerun()
                        else:
                            st.error("Invalid credentials or " + reg_msg.lower())
    st.stop()

# ── User State ────────────────────────────────────────────────────────────────
user_state = auth.get_state(st.session_state["username"], st.session_state["live_trading"])
acct_info = get_account_info(user_state)

# ── Bot Logic ─────────────────────────────────────────────────────────────────
BOT_INTERVAL = 15

def _bot_loop(asset: str, risk: float, uname: str, is_live: bool):
    while not st.session_state.get("stop_bot", False):
        try:
            b = get_bayse_sentiment(asset)
            s = get_news_sentiment(asset)
            result = fuse_signals(b["probability"], s["polarity"])

            st.session_state["bayse_prob"] = b["probability"]
            st.session_state["news_polarity"] = s["polarity"]
            st.session_state["conviction"] = result.conviction
            st.session_state["direction"] = result.direction
            st.session_state["headlines"] = s["headlines"]

            st.session_state["signal_history"].append((datetime.now(timezone.utc), result.conviction))
            if len(st.session_state["signal_history"]) > 60:
                st.session_state["signal_history"].pop(0)

            user_s = auth.get_state(uname, is_live)
            order = execute_trade(
                symbol=asset, side=result.direction,
                conviction=result.conviction, risk_tolerance=risk,
                state=user_s
            )

            log_entry = {
                "Time": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                "Asset": asset,
                "Action": result.direction,
                "Conviction": f"{result.conviction:.1%}",
                "Qty": f"{order['qty']:.4f}" if order["executed"] else "—",
                "Price": f"${order['price']:,.2f}" if order["executed"] else "—",
                "Status": "✅ Filled" if order["executed"] else "⏸ Blocked",
                "Reasoning": result.reasoning[:90],
            }
            st.session_state["trade_log"].insert(0, log_entry)
            st.session_state["trade_log"] = st.session_state["trade_log"][:50]
        except Exception as e:
            logging.error("Bot loop error: %s", e)
        
        for _ in range(BOT_INTERVAL * 5):
            if st.session_state.get("stop_bot"):
                break
            time.sleep(0.2)

def _toggle_bot():
    if not st.session_state["bot_running"]:
        st.session_state["stop_bot"] = False
        st.session_state["bot_running"] = True
        t = threading.Thread(
            target=_bot_loop,
            args=(st.session_state["asset"], st.session_state["risk_tolerance"], st.session_state["username"], st.session_state["live_trading"]),
            daemon=True
        )
        add_script_run_ctx(t)
        st.session_state["bot_thread"] = t
        t.start()
    else:
        st.session_state["stop_bot"] = True
        st.session_state["bot_running"] = False

# ── Callbacks ─────────────────────────────────────────────────────────────────
def trade_callback(sym, side, qty_key):
    qty = st.session_state.get(qty_key, 1.0)
    order = execute_trade(sym, side, conviction=1.0, risk_tolerance=1.0, manual_override=True, state=user_state, qty_override=qty)
    if order["executed"]:
        st.toast(f"✅ {side} {sym} Executed: {order['qty']:.4f} @ ${order['price']:,.2f}")
    else:
        st.toast(f"❌ {side} {sym} Failed: {order['reason']}")
    # No st.rerun() needed, Streamlit does it automatically after callback

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown('<div style="padding: 8px 0 20px;"><span style="font-size:26px;font-weight:700;color:#ffffff;"><span style="color:#00e65b;">⚡ Stock</span>tra</span></div>', unsafe_allow_html=True)
    
    st.markdown(f"**User**: {st.session_state['username']}")
    st.markdown(f"**Portfolio**: ${acct_info['portfolio_value']:,.2f}")
    
    mode = st.radio("Trading Mode", ["Paper", "Live"], index=1 if st.session_state["live_trading"] else 0)
    new_mode = (mode == "Live")
    if new_mode != st.session_state["live_trading"]:
        if st.session_state["bot_running"]:
            _toggle_bot()
        st.session_state["live_trading"] = new_mode
        st.rerun()

    st.markdown("---")
    page = st.radio("Navigation", ["Market", "My Assets", "Algo Dashboard"])
    st.session_state["current_page"] = page

    if page == "Algo Dashboard":
        st.markdown("---")
        st.session_state["asset"] = st.selectbox("Algo Asset", list(SYMBOL_MAP.keys()), index=list(SYMBOL_MAP.keys()).index(st.session_state["asset"]))
        st.session_state["risk_tolerance"] = st.slider("Risk Tolerance", 0.1, 1.0, st.session_state["risk_tolerance"], 0.05)
        
        btn_txt = "Stop Auto-Trade" if st.session_state["bot_running"] else "Start Auto-Trade"
        if st.button(btn_txt, use_container_width=True):
            _toggle_bot()
            st.rerun()

    if st.button("Logout", use_container_width=True):
        if st.session_state["bot_running"]:
            _toggle_bot()
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

# ── Main Content ──────────────────────────────────────────────────────────────
ICONS = {
    "AAPL": "🍏", "TSLA": "⚡", "NVDA": "🖥️", "SPY": "📈", 
    "AMZN": "📦", "MSFT": "🪟", "META": "🌐", "GOOGL": "🔍", 
    "XAUUSD": "🥇", "BTCUSD": "₿"
}

# Top right balance header
col_title, col_bal = st.columns([2, 1])
with col_bal:
    st.markdown(f"<div style='text-align: right; padding-top: 15px;'><span class='top-balance'>Cash: ${acct_info['cash']:,.2f}</span></div>", unsafe_allow_html=True)

if page == "Market":
    with col_title:
        st.title("Market Overview")
    
    st.markdown("Buy assets manually. Live Alpaca pricing.")
    cols = st.columns(4)
    for idx, sym in enumerate(SYMBOL_MAP.keys()):
        with cols[idx % 4]:
            price = get_price(sym)
            icon = ICONS.get(sym, "📊")
            st.markdown(f"""
            <div class="metric-card" style="margin-bottom:10px; text-align:center;">
                <div class="metric-label" style="font-size: 14px;">{icon} {sym}</div>
                <div class="metric-value" style="font-size: 24px;">${price:,.2f}</div>
            </div>""", unsafe_allow_html=True)
            
            qty_key = f"buy_qty_{sym}"
            st.number_input("Shares", min_value=0.0001, value=1.0, step=1.0, format="%.4f", key=qty_key)
            st.markdown('<div class="btn-buy">', unsafe_allow_html=True)
            st.button(f"Buy {sym}", key=f"buy_btn_{sym}", use_container_width=True, on_click=trade_callback, args=(sym, "BUY", qty_key))
            st.markdown('</div><br>', unsafe_allow_html=True)

elif page == "My Assets":
    with col_title:
        st.title("My Assets")
        
    st.markdown(f"**Total Portfolio**: ${acct_info['portfolio_value']:,.2f} | **Daily PnL**: <span style='color: {'#00e65b' if acct_info['daily_pnl'] >= 0 else '#ef4444'}'>${acct_info['daily_pnl']:,.2f}</span>", unsafe_allow_html=True)
    
    positions = user_state["positions"]
    has_assets = False
    cols = st.columns(3)
    idx = 0
    for sym, pos in positions.items():
        if pos["qty"] > 0:
            has_assets = True
            with cols[idx % 3]:
                price = get_price(sym)
                val = pos["qty"] * price
                icon = ICONS.get(sym, "📊")
                st.markdown(f"""
                <div class="metric-card" style="margin-bottom:10px;">
                    <div class="metric-label" style="font-size: 14px;">{icon} {sym}</div>
                    <div class="metric-value" style="font-size: 22px;">{pos['qty']:.4f} sh</div>
                    <div class="metric-sub">Avg Entry: ${pos.get('avg_entry', 0):,.2f} | Current Value: ${val:,.2f}</div>
                </div>""", unsafe_allow_html=True)
                
                qty_key = f"sell_qty_{sym}"
                st.number_input("Shares to sell", min_value=0.0001, max_value=float(pos['qty']), value=float(pos['qty']), step=1.0, format="%.4f", key=qty_key)
                st.markdown('<div class="btn-sell">', unsafe_allow_html=True)
                st.button(f"Sell {sym}", key=f"sell_btn_{sym}", use_container_width=True, on_click=trade_callback, args=(sym, "SELL", qty_key))
                st.markdown('</div><br>', unsafe_allow_html=True)
            idx += 1
            
    if not has_assets:
        st.info("You don't own any assets yet. Go to the Market page to buy.")

elif page == "Algo Dashboard":
    with col_title:
        st.title("Algorithmic Intelligence Dashboard")
        
    st.markdown(f"Running Algo on **{st.session_state['asset']}**")
    
    k1, k2, k3 = st.columns(3)
    with k1:
        st.markdown(f'<div class="metric-card"><div class="metric-label">Signal</div><div class="metric-value">{st.session_state["direction"]}</div></div>', unsafe_allow_html=True)
    with k2:
        st.markdown(f'<div class="metric-card"><div class="metric-label">Conviction</div><div class="metric-value">{st.session_state["conviction"]:.1%}</div></div>', unsafe_allow_html=True)
    with k3:
        st.markdown(f'<div class="metric-card"><div class="metric-label">Bot Status</div><div class="metric-value">{"ACTIVE" if st.session_state["bot_running"] else "IDLE"}</div></div>', unsafe_allow_html=True)
        
    st.markdown("### Activity Log")
    if st.session_state["trade_log"]:
        st.dataframe(pd.DataFrame(st.session_state["trade_log"]), use_container_width=True, hide_index=True)
    else:
        st.info("No algorithmic trades logged yet.")
        
    if st.session_state["bot_running"]:
        time.sleep(2)
        st.rerun()
