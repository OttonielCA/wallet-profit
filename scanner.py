import asyncio
import csv
import os
import sys
import json
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, MofNCompleteColumn
from rich.panel import Panel
from typing import List, Dict, Any
from main import fetch_pnl_unified, zerion
from models.response import PnLData
from models.database import save_scan_result
from utils.risk_engine import RiskEngine

console = Console()
SEMAPHORE = asyncio.Semaphore(5)

async def analyze_with_timeout(address: str, timeout: int = 40):
    async with SEMAPHORE:
        try:
            return await asyncio.wait_for(fetch_pnl_unified(address), timeout=timeout)
        except asyncio.TimeoutError:
            return {"error": "Request timed out"}, None, "timeout", "unknown"
        except Exception as e:
            return {"error": str(e)}, None, "exception", "unknown"

def parse_wallet_file(file_path: str) -> List[Dict[str, str]]:
    wallets = []
    if not os.path.exists(file_path): return []
    try:
        with open(file_path, mode='r') as f:
            lines = f.readlines()
            for line in lines:
                parts = [p.strip() for p in line.split(',')]
                if parts[0] and len(parts[0]) > 30:
                    wallets.append({"address": parts[0], "label": parts[1] if len(parts) > 1 else "Unknown"})
    except: pass
    return wallets

async def process_wallet(wallet: Dict[str, str], progress, task_id, results_list: List[Dict[str, Any]]):
    address = wallet['address']
    label = wallet['label']
    raw_data, pnl_dict, source, chain = await analyze_with_timeout(address)
    
    if pnl_dict:
        pnl = PnLData(**pnl_dict)
        roi_pct = (pnl.realized_gain / pnl.net_invested * 100) if pnl.net_invested > 0 else 0.0
        risk_analysis = {"is_safe": True, "type": "TRADER", "rating": "Unknown"}
        
        if chain == "solana" and "fallback" not in source:
            try:
                tx_data = await zerion.get_transactions(address, limit=50)
                risk_analysis = RiskEngine.analyze_solana_risk(pnl_dict, tx_data.get("data", []))
            except: pass
        elif chain == "evm":
            risk_analysis = RiskEngine.analyze_evm_risk(pnl_dict, raw_data.get("result", []))

        results_list.append({
            "address": address, "label": label, "chain": chain,
            "roi": roi_pct, "profit": pnl.realized_gain,
            "invested": pnl.net_invested, "risk_data": risk_analysis,
            "pnl_dict": pnl_dict, "source": source, "raw": raw_data
        })
    else:
        results_list.append({
            "address": address, "label": label, "chain": chain or "Error",
            "roi": -999, "profit": 0, "invested": 0, "risk_data": {"is_safe": False, "type": "ERROR"},
            "pnl_dict": None, "source": source, "raw": raw_data
        })
    progress.advance(task_id)

async def scan_wallets(file_path: str):
    wallets = parse_wallet_file(file_path)
    if not wallets: return
    leaderboard = []
    console.print(Panel(f"[bold green]Whale-Hunter Alpha Scanner[/bold green]\nScanning {len(wallets)} wallets...", border_style="cyan"))

    with Progress(SpinnerColumn(), TextColumn("[progress.description]{task.description}"), BarColumn(), MofNCompleteColumn(), console=console) as progress:
        task = progress.add_task("Analyzing wallets...", total=len(wallets))
        tasks = [process_wallet(w, progress, task, leaderboard) for w in wallets]
        await asyncio.gather(*tasks)

    # FILTER: Only Safe & Profitable
    clean_traders = [w for w in leaderboard if w["risk_data"].get("is_safe") and w["roi"] > 0]
    clean_traders.sort(key=lambda x: x['roi'], reverse=True)
    top_10_clean = clean_traders[:10]
    
    saved_count = 0
    for t in top_10_clean:
        try:
            save_scan_result(t["address"], t["label"], t["chain"], t["pnl_dict"], t["source"], json.dumps(t["raw"]))
            saved_count += 1
        except: pass

    table = Table(title="Clean Top 10 (Safe ROI Ranked)", show_lines=True)
    table.add_column("Rank", justify="center")
    table.add_column("Trader (Label)", style="cyan")
    table.add_column("ROI %", justify="right")
    table.add_column("Alpha Rating", justify="center")
    table.add_column("Type", justify="center")
    table.add_column("Status", justify="center")

    leaderboard.sort(key=lambda x: x['roi'], reverse=True)
    for i, trader in enumerate(leaderboard, 1):
        roi_str = f"{trader['roi']:,.1f}%"
        roi_color = "green" if trader['roi'] >= 1000 else "yellow" if trader['roi'] > 0 else "red"
        if trader['roi'] == -999: roi_str = "N/A"
        
        status = "[bold green]SAVED[/bold green]" if trader in top_10_clean else "[dim]Checked[/dim]"
        if not trader['risk_data'].get('is_safe'): status = "[red]REJECTED (Risk)[/red]"

        table.add_row(str(i), f"{trader['label']}\n[dim]{trader['address'][:12]}...[/dim]", 
                      f"[{roi_color}]{roi_str}[/{roi_color}]", 
                      trader['risk_data'].get('rating', 'Lucky'),
                      trader['risk_data'].get('type', 'Unknown'), status)

    console.print("\n")
    console.print(table)
    console.print(f"\n[bold green]Success:[/bold green] Saved the top {saved_count} clean traders to database.")

if __name__ == "__main__":
    file = sys.argv[1] if len(sys.argv) > 1 else "wallets.csv"
    asyncio.run(scan_wallets(file))
