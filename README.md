# 🧠 Wallet Profit — Multi-Chain Alpha Tracker

A Python backend service that analyzes the **Profit & Loss (PnL)** of cryptocurrency wallets across **Solana** and **EVM** chains. Identify high-performance traders, score their risk profiles, and track god-tier wallets over time.

## ✨ Features

- **Multi-Chain Support** — Solana (via Zerion API) and EVM/Ethereum (via Moralis API)
- **Smart Routing** — Automatically detects address type and routes to the correct data source
- **Risk Engine** — Classifies wallets by trader type, alpha score, and risk/reward ratio
- **Interactive CLI** — Rich terminal UI with tables, panels, and color-coded PnL reports
- **Batch Scanner** — Scan hundreds of wallets from a CSV file with concurrent processing
- **REST API** — FastAPI server with auto-generated Swagger docs for frontend integration
- **SQLite Persistence** — Automatically saves top-performing, risk-verified wallets to a local database
- **Portfolio Fallback** — Falls back to portfolio data when PnL endpoint returns errors

## 📁 Project Structure

```
wallet-profit/
├── .env                    # API keys (not tracked by git)
├── .env.example            # Template for required environment variables
├── .gitignore
├── requirements.txt        # Python dependencies
├── main.py                 # FastAPI app + interactive CLI
├── scanner.py              # Batch wallet scanner
├── wallets.csv             # Input wallet list for batch scanning
├── wallets.db              # SQLite database (auto-created, not tracked)
├── models/
│   ├── response.py         # Pydantic models (PnLData, PnLResponse, WalletAddress)
│   └── database.py         # SQLModel ORM models + DB helpers
└── utils/
    ├── zerion_client.py    # Zerion API client (Solana PnL, transactions, portfolio)
    ├── moralis_client.py   # Moralis API client (EVM PnL)
    └── risk_engine.py      # Risk analysis & trader classification
```

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- A [Zerion API key](https://developers.zerion.io) (for Solana wallets)
- A [Moralis API key](https://admin.moralis.io) (for EVM wallets)

### Installation

```bash
# Clone the repo
git clone https://github.com/OttonielCA/wallet-profit.git
cd wallet-profit

# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Set up your environment variables
cp .env.example .env
# Then edit .env and add your actual API keys
```

## 📖 Usage

### Interactive CLI (Single Wallet)

```bash
# Launch the interactive prompt
python main.py

# Or pass an address directly
python main.py <solana_or_evm_address>
```

You'll see a rich terminal report with realized/unrealized gains, ROI, risk rating, and trader classification.

### Batch Scanner

```bash
# Scan wallets from the default wallets.csv
python scanner.py

# Or specify a custom file
python scanner.py my_wallets.csv
```

The scanner processes wallets concurrently (5 at a time), runs risk analysis on each, and saves the top clean traders to the database. Results are displayed in a ranked leaderboard.

#### CSV Format

```csv
address,label
9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin,Trader1
0x1234567890abcdef1234567890abcdef12345678,EVMTrader
```

### REST API

```bash
uvicorn main:app --reload
```

Then open [http://localhost:8000/docs](http://localhost:8000/docs) for the interactive Swagger UI.

#### Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/api/v1/pnl/{address}` | Get PnL for any Solana or EVM wallet |
| `GET` | `/api/v1/wallets` | List all saved wallets from the database |
| `GET` | `/api/v1/wallets/{address}/history` | Get performance snapshot history for a wallet |

#### Example Response

```json
{
  "status": "success",
  "address": "9xQeWv...",
  "chain": "solana",
  "currency": "usd",
  "data": {
    "realized_gain": 1245.67,
    "unrealized_gain": -89.12,
    "total_gain": 1156.55,
    "net_invested": 5000.00,
    "total_fee": 142.30,
    "received_external": 25000.00,
    "sent_external": 18000.00,
    "last_updated": "2026-01-27T16:41:00Z"
  },
  "meta": {
    "source": "zerion",
    "cached": false
  }
}
```

## 🔑 Environment Variables

| Variable | Description | Required |
|----------|-------------|----------|
| `ZERION_API_KEY` | API key for Zerion (Solana data) | Yes |
| `MORALIS_API_KEY` | API key for Moralis (EVM data) | Yes |

## 🛡️ Risk Engine

The built-in risk engine evaluates wallets based on:

- **ROI %** — Return on investment from realized gains
- **R:R Ratio** — Risk-to-reward ratio from transaction history
- **Alpha Score** — Composite score (0–100) rating trader quality
- **Trader Classification** — Categorizes wallets (e.g., `TRADER`, `WHALE`, `UNVERIFIED`)
- **Safety Check** — Filters out suspicious wallets before saving to the database

Only wallets that pass the safety check **and** meet the ROI threshold (≥1000%) are persisted as "god-tier" traders.

## 📝 License

This project is licensed under the [MIT License](LICENSE).
