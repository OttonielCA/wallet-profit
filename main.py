import asyncio
import sys
import json
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, IntPrompt
from rich import box
from typing import Optional, List
from sqlmodel import Session, select
from models.response import PnLResponse, PnLData, WalletAddress
from utils.zerion_client import ZerionClient
from utils.moralis_client import MoralisClient
from models.database import create_db_and_tables, save_scan_result, engine, Wallet, PerformanceSnapshot
from utils.risk_engine import RiskEngine

app = FastAPI(title="Multi-Chain PnL API", version="1.1.0")

# CORS for Next.js UI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # In production, restrict this to your domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

zerion = ZerionClient()
moralis = MoralisClient()

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

async def fetch_pnl_unified(address_str: str):
    """Smart routing for PnL fetching based on address type"""
    try:
        addr = WalletAddress.validate(address_str)
    except ValueError as e:
        return {"error": str(e)}, None, "validation", "unknown"

    chain = addr.chain_type
    
    if chain == "solana":
        source = "zerion"
        try:
            raw_data = await zerion.get_solana_pnl(addr, "usd")
            if "error" not in raw_data:
                return raw_data, zerion.parse_pnl_data(raw_data), source, chain
            if "error" in raw_data:
                portfolio_data = await zerion.get_portfolio(addr, "usd")
                if "error" not in portfolio_data:
                    return portfolio_data, zerion.parse_portfolio_fallback(portfolio_data), f"{source} (fallback)", chain
        except Exception:
            portfolio_data = await zerion.get_portfolio(addr, "usd")
            if "error" not in portfolio_data:
                return portfolio_data, zerion.parse_portfolio_fallback(portfolio_data), f"{source} (fallback)", chain
    else: # EVM
        source = "moralis"
        raw_data = await moralis.get_evm_pnl(addr, "eth")
        if "error" not in raw_data:
            return raw_data, moralis.parse_pnl_data(raw_data), source, chain
            
    return raw_data, None, source, chain

@app.get("/api/v1/pnl/{address}", response_model=PnLResponse)
async def get_pnl(address: str):
    raw_data, pnl_dict, source, chain = await fetch_pnl_unified(address)
    if pnl_dict is None:
        raise HTTPException(status_code=502, detail=raw_data.get("error", "Source API failure"))
    return PnLResponse(address=address, chain=chain, data=PnLData(**pnl_dict), meta={"source": source, "cached": False})

@app.get("/api/v1/wallets")
async def list_wallets():
    """Returns all tracked wallets from the database"""
    with Session(engine) as session:
        wallets = session.exec(select(Wallet)).all()
        return wallets

@app.get("/api/v1/wallets/{address}/history")
async def get_wallet_history(address: str):
    """Returns the performance history of a specific wallet"""
    with Session(engine) as session:
        statement = select(PerformanceSnapshot).where(PerformanceSnapshot.wallet_address == address).order_by(PerformanceSnapshot.timestamp.desc())
        history = session.exec(statement).all()
        return history

async def display_pnl(address: str, console: Console, label: str = "Unknown"):
    """Internal helper to fetch and display PnL in the CLI"""
    with console.status(f"[bold green]Analyzing {address[:8]}...[/bold green]"):
        raw_data, pnl_dict, source, chain = await fetch_pnl_unified(address)
        if pnl_dict is None:
            console.print(f"[bold red]Error ({source}):[/bold red] {raw_data.get('error')}")
            return False
            
        data = PnLData(**pnl_dict)
        risk_analysis = {"is_safe": False, "rating": "Unknown", "alpha_score": 0, "type": "UNVERIFIED", "rr_ratio": 0}
        
        if chain == "solana" and "fallback" not in source:
            tx_data = await zerion.get_transactions(address, limit=100)
            rr_stats = zerion.calculate_rr_stats(tx_data)
            risk_analysis = RiskEngine.analyze_solana_risk(pnl_dict, tx_data.get("data", []), rr_stats)
        elif chain == "evm":
            risk_analysis = RiskEngine.analyze_evm_risk(pnl_dict, raw_data.get("result", []))

        roi_pct = (data.realized_gain / data.net_invested * 100) if data.net_invested > 0 else 0.0
        saved_status = "[dim gray]Not saved (Criteria not met)[/dim gray]"
        
        if risk_analysis["is_safe"] and roi_pct >= 1000 and data.realized_gain > 0:
            try:
                save_scan_result(address, label, chain, pnl_dict, source, json.dumps(raw_data))
                saved_status = "[bold green]GOD-TIER TRADER! Saved to database.[/bold green]"
            except Exception as e:
                saved_status = f"[dim red]Database Error: {e}[/dim red]"
        elif not risk_analysis["is_safe"]:
            saved_status = f"[bold red]REJECTED ({risk_analysis['type']})[/bold red]"

        table = Table(title=f"{chain.upper()} Alpha Report (USD)", box=box.ROUNDED, show_header=True, header_style="bold cyan")
        table.add_column("Metric", style="dim")
        table.add_column("Value", justify="right")
        def format_val(val: float):
            color = "green" if val >= 0 else "red"
            return f"[{color}]USD {val:,.2f}[/{color}]"
        table.add_row("Realized Gain", format_val(data.realized_gain))
        table.add_row("ROI %", f"[bold green]{roi_pct:,.1f}%[/bold green]" if roi_pct >= 1000 else f"{roi_pct:,.1f}%")
        rr_val = risk_analysis.get("rr_ratio", 0)
        rr_color = "green" if rr_val >= 2 else ("yellow" if rr_val >= 1 else "red")
        table.add_row("R:R Ratio", f"[{rr_color}]{rr_val:.2f}:1[/{rr_color}]")
        table.add_row("Alpha Rating", f"[bold gold1]{risk_analysis['rating']}[/bold gold1] ({risk_analysis['alpha_score']}/100)")
        table.add_row("Trader Type", f"[bold]{risk_analysis['type']}[/bold]")

        console.print("\n")
        console.print(Panel(
            f"[bold cyan]Wallet:[/bold cyan] [white]{address}[/white]\n"
            f"[bold cyan]Status:[/bold cyan] {saved_status}",
            title="[bold green]Alpha Intelligence Dashboard[/bold green]",
            expand=False, border_style="green"
        ))
        console.print(table)
        console.print("\n")
        return True

async def cli_main():
    create_db_and_tables()
    console = Console()
    if len(sys.argv) > 1:
        await display_pnl(sys.argv[1], console)
        return
    console.print(Panel.fit("[bold green]Welcome to Multi-Chain Alpha Tracker[/bold green]", border_style="cyan"))
    while True:
        wallet_address = Prompt.ask("\n[bold green]Enter Wallet Address[/bold green] (or 'exit')")
        if not wallet_address or wallet_address.lower() == 'exit': break
        await display_pnl(wallet_address, console)

if __name__ == "__main__":
    asyncio.run(cli_main())
