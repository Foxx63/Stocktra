# ⚡ Stocktra

Stocktra is a premium, professional-grade algorithmic trading dashboard built on top of **Streamlit**. It seamlessly fuses Bayesian market probabilities (via Bayse Markets) with live news sentiment algorithms to intelligently manage, buy, and sell US equities automatically.

![Stocktra Cover](https://via.placeholder.com/1000x400/0a0e1a/00e65b?text=Stocktra+-+Algorithmic+Intelligence)

## 🚀 Features

* **Intelligent Auto-Trading Bot**: Operates seamlessly in the background to execute trades based on fused signal logic (Bayesian Market probabilities + NLP News Sentiment).
* **Live Alpaca Integration**: Real-time market execution and live bid/ask pricing using the `alpaca-py` SDK.
* **Paper & Live Trading Modes**: Effortlessly toggle between testing algorithms in the paper environment and putting real capital at risk in the live markets. Balances are individually tracked.
* **Granular Asset Management**: A custom "My Assets" portal lets you manage held assets and quickly specify execution quantities.
* **Sleek UI/UX**: Designed to rival production FinTech apps with a responsive dark mode layout and neon green branding.

## 🛠️ Tech Stack

- **Frontend/Backend**: Python & Streamlit
- **Brokerage API**: Alpaca SDK (`alpaca-py`)
- **Data Engineering**: Plotly (data visualization), Pandas, NumPy
- **Sentiment**: TextBlob (NLP text processing)

## ⚙️ Installation & Setup

1. **Clone the repo** and navigate to the root directory.
2. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
3. **Configure Environment Variables**:
   Copy `.env.example` to `.env` and insert your Alpaca API credentials.
   ```env
   ALPACA_API_KEY=your_api_key
   ALPACA_SECRET_KEY=your_secret_key
   ```
4. **Run the application**:
   ```bash
   python -m streamlit run app.py
   ```

## 🧠 Architecture Overview

### 1. Bayse Intelligence (`modules/bayse_intelligence.py`)
Mocks real-world prediction markets by sourcing underlying probabilities of financial events (e.g. CPI prints, Earnings beats).

### 2. Sentiment Engine (`modules/sentiment_engine.py`)
Aggregates live and historical headlines concerning specific ticker symbols and computes sentiment polarity (-1.0 to 1.0) using Natural Language Processing.

### 3. Signal Fusion (`modules/signal_fusion.py`)
The logic center. It mathematically scales the Bayesian intelligence against the news sentiment to determine an ultimate algorithmic *Conviction Score*.

### 4. Execution Engine (`modules/alpaca_execution.py`)
Interfaces with the Alpaca API to calculate position sizing (risk management) and reliably transmit limit/market orders to the live network.

---
*Disclaimer: Stocktra is built for educational and development purposes. Algorithmic trading carries significant financial risk.*
