import httpx
import os
from dotenv import load_dotenv
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from typing import Dict, Any, List

load_dotenv()

MORALIS_API_KEY = os.getenv("MORALIS_API_KEY")
BASE_URL = "https://deep-index.moralis.io/api/v2.2"

class MoralisClient:
    def __init__(self):
        self.api_key = MORALIS_API_KEY
        self.headers = {
            "Accept": "application/json",
            "X-API-Key": self.api_key
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=10),
        retry=retry_if_exception_type((httpx.HTTPStatusError, httpx.RequestError)),
        reraise=True
    )
    async def get_evm_pnl(self, address: str, chain: str = "eth") -> Dict[str, Any]:
        if not self.api_key or "YOUR_MORALIS_API_KEY" in self.api_key:
             return {"error": "Moralis API key not configured"}

        async with httpx.AsyncClient(headers=self.headers, timeout=30.0) as client:
            url = f"{BASE_URL}/wallets/{address}/profitability"
            params = {"chain": chain}
            response = await client.get(url, params=params)
            if response.status_code == 429: response.raise_for_status()
            if response.status_code != 200: return {"error": f"Moralis API error: {response.status_code}", "detail": response.text}
            return response.json()

    async def get_history(self, address: str, chain: str = "eth", limit: int = 50) -> Dict[str, Any]:
        """Fetch transaction history for farmer detection"""
        async with httpx.AsyncClient(headers=self.headers, timeout=30.0) as client:
            url = f"{BASE_URL}/wallets/{address}/history"
            params = {"chain": chain, "limit": limit}
            response = await client.get(url, params=params)
            if response.status_code != 200: return {"error": f"History fetch failed: {response.status_code}"}
            return response.json()

    def parse_pnl_data(self, raw_data: Dict[str, Any]) -> Dict[str, Any]:
        results: List[Dict[str, Any]] = raw_data.get("result", [])
        total_realized_profit = 0.0
        total_invested = 0.0
        total_sold_usd = 0.0
        for token in results:
            try:
                total_realized_profit += float(token.get("realized_profit_usd") or 0.0)
                total_invested += float(token.get("total_usd_invested") or 0.0)
                total_sold_usd += float(token.get("total_sold_usd") or 0.0)
            except: continue
        return {
            "realized_gain": total_realized_profit,
            "unrealized_gain": 0.0,
            "total_gain": total_realized_profit,
            "net_invested": total_invested,
            "total_fee": 0.0,
            "received_external": 0.0,
            "sent_external": total_sold_usd
        }
