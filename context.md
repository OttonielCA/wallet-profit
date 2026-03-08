# Project Context File – Solana Wallet PnL Tracker (Zerion API)

**Project Name:** Solana PnL Tracker  
**Main Goal:** Build a backend service that, given any Solana wallet address, returns its **Profit & Loss** (PnL) information using the Zerion API — focused exclusively on Solana chain activity (memecoins, tokens, SOL).

**Target Use Cases (in order of priority):**
1. Quick PnL lookup for single wallets (CLI + future API)
2. Batch lookup for multiple wallets
3. Later: detect potentially interesting / high-performance wallets (big realized gains, consistent wins, etc.)

**Current Phase:** MVP – reliable single-wallet PnL fetch + clean CLI testing interface

## 1. Core Requirements

- **Only Solana wallets** (no Ethereum, no multi-chain for now)
- Use **Zerion API** → endpoint: `GET /v1/wallets/{address}/pnl/`
- Must support query parameter `currency=usd` (default)
- Must hide Zerion API key → loaded only from environment variable
- Must validate that input is a valid Solana address (base58, length 32–44 chars)
- Must handle HTTP errors cleanly (429 rate limit, 404 not found, 5xx, etc.)
- Must be easy to test from command line without running a server

## 2. Technologies (MVP stack – keep it minimal)

- Language: **Python 3.10+**
- Web framework: **FastAPI** (very fast to prototype, great async support, automatic OpenAPI docs)
- HTTP client: **httpx** (async, modern, timeouts, easy retries)
- Retry library: **tenacity** (clean exponential backoff for 429/5xx)
- Validation: **pydantic** (built into FastAPI + custom SolanaAddress type)
- Environment: **python-dotenv** (load .env file)
- Running: **uvicorn** (ASGI server)

**Do NOT use:**
- Flask (slower async)
- requests (blocking)
- No ORM / database yet (only if we add caching or history later)

## 3. Zerion API – Critical Details

Base URL:  
`https://api.zerion.io/v1`

Authentication:  
HTTP Basic Auth  
- Username = your Zerion API key  
- Password = empty string  
Example in httpx: `auth=(ZERION_API_KEY, "")`

Main endpoint for this project:  
```
GET https://api.zerion.io/v1/wallets/{address}/pnl/?currency=usd
```

Important response fields (inside `data.attributes`):
- realized_gain
- unrealized_gain
- total_gain = realized + unrealized
- net_invested
- total_fee
- received_external
- sent_external

Most important fields for display / analysis:
- realized_gain
- unrealized_gain
- total_gain
- net_invested
- total_fee

Rate limits (free tier rough):
- ~3–5 requests per second
- Daily soft cap around few thousand calls

## 4. Must-have Features (MVP)

1. **Single wallet endpoint**  
   Path: `GET /api/v1/solana/pnl/{address}`  
   Query params: `?currency=usd` (also allow eur, eth, sol, btc)

2. **Strong Solana address validation**  
   - Length 32–44 characters  
   - Only base58 alphabet  
   - Raise 400 Bad Request if invalid

3. **Clean JSON response structure**

```json
{
  "status": "success",
  "address": "9xQe...base58",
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

4. **CLI testing mode**  
   When running the file directly:

```bash
python main.py 9xQeWv... usd
```

→ prints clean JSON or error message

5. **Retry logic**  
   - Retry 3–4 times on 429 and 5xx  
   - Exponential backoff (2s → 4s → 8s → 16s)  
   - Use `tenacity` library

## 5. Nice-to-have (Phase 2 – after MVP works)

- Redis caching (key: `sol:pnl:{address}:{currency}`, TTL 5–15 min)
- Batch endpoint: `POST /api/v1/solana/pnl/batch` with list of addresses
- Simple rate limiting on your own API (slowapi)
- Historical snapshots (save PnL every X hours for watched wallets)
- Basic alerting logic (e.g. realized_gain > $10k in last 24h)

## 6. Project File Structure (suggested)

```
solana-pnl-tracker/
├── .env                  # ZERION_API_KEY=zk_dev_...
├── requirements.txt
├── main.py               # FastAPI app + CLI mode
├── utils/
│   └── zerion_client.py  # httpx client + retry logic
└── models/
    └── response.py       # Pydantic models
```

## 7. Quick Start Instructions (for you / agent)

1. `pip install fastapi uvicorn httpx tenacity pydantic python-dotenv`
2. Create `.env` with `ZERION_API_KEY=your_key_here`
3. Run CLI test: `python main.py <solana_address> [currency]`
4. Run server: `uvicorn main:app --reload`

## 8. Important Rules for Implementation

- Never print or log the Zerion API key
- Never expose the key in any response / error message
- Always use async httpx
- Keep error messages user-friendly but safe
- Do not fetch any other Zerion endpoints for MVP (only /pnl/)
- Focus on speed of development and clarity over premature optimization

Good luck — build it clean, test it hard, make it fast.

Start with the CLI version first — make sure `python main.py <address>` works perfectly before adding the API routes.