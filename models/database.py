from typing import Optional, List
from sqlmodel import Field, SQLModel, create_engine, Session, select
from datetime import datetime
import os

class Wallet(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    address: str = Field(index=True, unique=True)
    label: Optional[str] = None
    chain: str = Field(index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_scanned: datetime = Field(default_factory=datetime.utcnow)

class PerformanceSnapshot(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    wallet_address: str = Field(index=True)
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    realized_gain: float
    unrealized_gain: float
    total_gain: float
    net_invested: float
    total_fee: float
    roi_pct: float
    source: str
    raw_response_json: Optional[str] = None

# Database Setup
sqlite_file_name = "wallets.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"
engine = create_engine(sqlite_url, echo=False)

def create_db_and_tables():
    SQLModel.metadata.create_all(engine)

def save_scan_result(address: str, label: str, chain: str, pnl_dict: dict, source: str, raw_json: str = None):
    with Session(engine) as session:
        # 1. Update or Create Wallet entry
        statement = select(Wallet).where(Wallet.address == address)
        wallet = session.exec(statement).first()
        
        if not wallet:
            wallet = Wallet(address=address, label=label, chain=chain)
            session.add(wallet)
        else:
            wallet.label = label
            wallet.last_scanned = datetime.utcnow()
        
        # 2. Add Performance Snapshot
        roi = 0.0
        if pnl_dict.get("net_invested", 0) > 0:
            roi = (pnl_dict.get("realized_gain", 0) / pnl_dict.get("net_invested")) * 100
            
        snapshot = PerformanceSnapshot(
            wallet_address=address,
            realized_gain=pnl_dict.get("realized_gain", 0.0),
            unrealized_gain=pnl_dict.get("unrealized_gain", 0.0),
            total_gain=pnl_dict.get("total_gain", 0.0),
            net_invested=pnl_dict.get("net_invested", 0.0),
            total_fee=pnl_dict.get("total_fee", 0.0),
            roi_pct=roi,
            source=source,
            raw_response_json=raw_json
        )
        session.add(snapshot)
        session.commit()
