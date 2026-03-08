from typing import List, Dict, Any
from datetime import datetime

class RiskEngine:
    @staticmethod
    def analyze_solana_risk(pnl_data: Dict[str, Any], transactions: List[Dict[str, Any]], rr_stats: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Analyzes Solana transaction history to detect MEV bots and Farmers.
        """
        if not transactions:
            return {
                "is_safe": False, "risk_score": 100, "flags": ["INSUFFICIENT_DATA"], 
                "alpha_score": 0, "rating": "Unknown", "type": "UNVERIFIED", "rr_ratio": 0
            }

        flags = []
        risk_score = 0
        
        # 1. MEV Detection
        timestamps = []
        for tx in transactions:
            try:
                ts_str = tx.get("attributes", {}).get("mined_at")
                if ts_str: timestamps.append(datetime.fromisoformat(ts_str.replace('Z', '+00:00')))
            except: continue
        
        if len(timestamps) > 1:
            same_block_count = sum(1 for i in range(len(timestamps)-1) if abs((timestamps[i] - timestamps[i+1]).total_seconds()) < 10)
            if same_block_count / len(timestamps) > 0.4:
                flags.append("MEV_DNA_HFT")
                risk_score += 60

        # 2. Farmer Detection
        roi_pct = (pnl_data.get("realized_gain", 0) / pnl_data.get("net_invested") * 100) if pnl_data.get("net_invested", 0) > 0 else 0.0
        if roi_pct > 10000 and pnl_data.get("net_invested") < 50:
            flags.append("Farmer_DNA_LOW_CAP_MOON")
            risk_score += 40

        # 3. Alpha Scoring
        alpha_score = 0
        if len(timestamps) > 0:
            wallet_age_days = (datetime.now().astimezone() - timestamps[-1]).days
            alpha_score += min(25, wallet_age_days // 10) # 2.5 pts per 10 days
        alpha_score += min(25, len(transactions) // 2) # 0.5 pts per tx
        
        # RISK:REWARD IMPACT
        rr_ratio = 0
        if rr_stats:
            rr_ratio = rr_stats.get("rr_ratio", 0)
            if rr_ratio >= 3.0: alpha_score += 40
            elif rr_ratio >= 1.5: alpha_score += 20
            elif rr_ratio < 0.8: alpha_score -= 20 # Penalize poor R:R

        rating = "Lucky"
        if alpha_score >= 70: rating = "Master"
        elif alpha_score >= 40: rating = "Skilled"

        if len(transactions) < 5:
            return {"is_safe": False, "risk_score": 50, "alpha_score": alpha_score, "rating": "Unknown", "flags": ["LOW_TX"], "type": "UNVERIFIED", "rr_ratio": rr_ratio}

        return {
            "is_safe": risk_score < 50,
            "risk_score": risk_score,
            "alpha_score": max(0, alpha_score),
            "rating": rating,
            "flags": flags,
            "type": "MEV_BOT" if risk_score >= 50 else ("FARMER" if risk_score >= 30 else "TRADER"),
            "rr_ratio": rr_ratio
        }

    @staticmethod
    def analyze_evm_risk(pnl_data: Dict[str, Any], moralis_result: List[Dict[str, Any]]) -> Dict[str, Any]:
        if not moralis_result:
            return {"is_safe": False, "risk_score": 100, "flags": ["INSUFFICIENT_DATA"], "alpha_score": 0, "rating": "Unknown", "type": "UNVERIFIED", "rr_ratio": 0}

        flags = []
        risk_score = 0
        
        # Calculate R:R for EVM
        wins = [float(t.get("realized_profit_usd") or 0) for t in moralis_result if float(t.get("realized_profit_usd") or 0) > 5]
        losses = [abs(float(t.get("realized_profit_usd") or 0)) for t in moralis_result if float(t.get("realized_profit_usd") or 0) < -5]
        avg_win = sum(wins)/len(wins) if wins else 0
        avg_loss = sum(losses)/len(losses) if losses else 0
        rr_ratio = avg_win / avg_loss if avg_loss > 0 else (5.0 if avg_win > 0 else 0)

        # Alpha Scoring
        alpha_score = 0
        if len(moralis_result) > 10: alpha_score += 20
        if rr_ratio >= 2.5: alpha_score += 40
        elif rr_ratio >= 1.2: alpha_score += 20
        
        rating = "Lucky"
        if alpha_score >= 60: rating = "Master"
        elif alpha_score >= 30: rating = "Skilled"

        is_safe = len(moralis_result) >= 3
        return {
            "is_safe": is_safe,
            "risk_score": 0 if is_safe else 50,
            "alpha_score": alpha_score,
            "rating": rating,
            "flags": flags,
            "type": "TRADER" if is_safe else "UNVERIFIED",
            "rr_ratio": rr_ratio
        }
