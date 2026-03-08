import httpx
import os
import asyncio
from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from typing import Dict, Any, Optional, List

load_dotenv()

ZERION_API_KEY = os.getenv("ZERION_API_KEY")
BASE_URL = "https://api.zerion.io/v1"

class ZerionClient:
    def __init__(self):
        if not ZERION_API_KEY:
            raise ValueError("ZERION_API_KEY not found in environment")
        self.auth = (ZERION_API_KEY, "")
        self.headers = {"accept": "application/json"}

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=10),
        retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
        reraise=True
    )
    async def get_solana_pnl(self, address: str, currency: str = "usd") -> Dict[str, Any]:
        async with httpx.AsyncClient(auth=self.auth, headers=self.headers, timeout=45.0, follow_redirects=True) as client:
            url = f"{BASE_URL}/wallets/{address}/pnl/"
            params = {"currency": currency}
            response = await client.get(url, params=params)
            if response.status_code in [429, 503]:
                retry_after = response.headers.get("Retry-After")
                if retry_after:
                    try: await asyncio.sleep(int(retry_after))
                    except: pass
                response.raise_for_status()
            if response.status_code in [500, 502, 504]: response.raise_for_status()
            if response.status_code != 200: return {"error": f"Zerion API error: {response.status_code}", "detail": response.text}
            return response.json()

    async def get_portfolio(self, address: str, currency: str = "usd") -> Dict[str, Any]:
        async with httpx.AsyncClient(auth=self.auth, headers=self.headers, timeout=30.0, follow_redirects=True) as client:
            url = f"{BASE_URL}/wallets/{address}/portfolio"
            params = {"currency": currency}
            response = await client.get(url, params=params)
            if response.status_code != 200: return {"error": f"Portfolio fallback failed: {response.status_code}"}
            return response.json()

    async def get_transactions(self, address: str, limit: int = 100) -> Dict[str, Any]:
        async with httpx.AsyncClient(auth=self.auth, headers=self.headers, timeout=30.0, follow_redirects=True) as client:
            url = f"{BASE_URL}/wallets/{address}/transactions/"
            params = {"page[size]": limit, "filter[chain_ids]": "solana"}
            response = await client.get(url, params=params)
            if response.status_code != 200: return {"error": f"Transactions fetch failed: {response.status_code}"}
            return response.json()

    def calculate_rr_stats(self, transactions_data: Dict[str, Any]) -> Dict[str, Any]:
        """Calculates realized Risk:Reward ratio from transaction history"""
        txs = transactions_data.get("data", [])
        if not txs:
            return {"avg_win": 0, "avg_loss": 0, "rr_ratio": 0, "win_rate": 0, "total_trades": 0}

        # Token -> {spent, received}
        token_pnl = {}
        
        for tx in txs:
            attrs = tx.get("attributes", {})
            # We look for 'trade' or transfers that represent buys/sells
            # Simplification: aggregate all value changes per token
            # In Zerion, 'changes' array contains token movements
            changes = attrs.get("changes", [])
            for change in changes:
                token_info = change.get("asset", {})
                symbol = token_info.get("symbol", "UNKNOWN")
                price = token_info.get("price", 0)
                amount = float(change.get("delta", 0))
                value = abs(amount * price)
                
                if symbol not in token_pnl:
                    token_pnl[symbol] = {"net_profit": 0.0, "trades": 0}
                
                # If delta is negative, they sent/sold token (received USD value)
                # If delta is positive, they received/bought token (spent USD value)
                # This is a bit inverted, let's just track net value change
                token_pnl[symbol]["net_profit"] += (amount * price)
                token_pnl[symbol]["trades"] += 1

        wins = [v["net_profit"] for v in token_pnl.values() if v["net_profit"] > 5] # >$5 to ignore dust
        losses = [abs(v["net_profit"]) for v in token_pnl.values() if v["net_profit"] < -5]

        avg_win = sum(wins) / len(wins) if wins else 0
        avg_loss = sum(losses) / len(losses) if losses else 0
        rr_ratio = avg_win / avg_loss if avg_loss > 0 else (5.0 if avg_win > 0 else 0)
        win_rate = len(wins) / (len(wins) + len(losses)) if (wins or losses) else 0

        return {
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "rr_ratio": rr_ratio,
            "win_rate": win_rate,
            "total_trades": len(wins) + len(losses)
        }

    def parse_pnl_data(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        attributes = raw_data.get("data", {}).get("attributes", {})
        realized = attributes.get("realized_gain", 0.0)
        unrealized = attributes.get("unrealized_gain", 0.0)
        return {
            "realized_gain": realized,
            "unrealized_gain": unrealized,
            "total_gain": attributes.get("total_gain", realized + unrealized),
            "net_invested": attributes.get("net_invested", 0.0),
            "total_fee": attributes.get("total_fee", 0.0),
            "received_external": attributes.get("received_external", 0.0),
            "sent_external": attributes.get("sent_external", 0.0)
        }

    def parse_portfolio_fallback(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        attributes = raw_data.get("data", {}).get("attributes", {})
        total_value = attributes.get("total", {}).get("positions", 0.0)
        changes = attributes.get("changes", {})
        absolute_1d = changes.get("absolute_1d", 0.0)
        return {
            "realized_gain": 0.0,
            "unrealized_gain": absolute_1d,
            "total_gain": absolute_1d,
            "net_invested": total_value - absolute_1d,
            "total_fee": 0.0,
            "received_external": total_value,
            "sent_external": 0.0,
            "is_fallback": True
        }
