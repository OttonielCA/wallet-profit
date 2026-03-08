from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any
from datetime import datetime
import re

class WalletAddress(str):
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if not isinstance(v, str):
            raise TypeError('string required')
        
        # EVM Check
        if re.match(r'^0x[a-fA-F0-9]{40}$', v):
            return cls(v)
            
        # Solana Check (Base58 check, length 32-44)
        if re.match(r'^[1-9A-HJ-NP-Za-km-z]{32,44}$', v):
            return cls(v)
            
        raise ValueError('Invalid Wallet address format (Supported: Solana, EVM)')

    @property
    def chain_type(self) -> str:
        if self.startswith("0x"):
            return "evm"
        return "solana"

class PnLData(BaseModel):
    realized_gain: float
    unrealized_gain: float
    total_gain: float
    net_invested: float
    total_fee: float
    received_external: float
    sent_external: float
    last_updated: datetime = Field(default_factory=datetime.utcnow)

class PnLResponse(BaseModel):
    status: str = "success"
    address: str
    chain: str
    currency: str = "usd"
    data: PnLData
    meta: Dict[str, Any] = {"source": "unknown", "cached": False}
