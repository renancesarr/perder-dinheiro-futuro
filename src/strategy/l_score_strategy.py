"""
Strategy Module: L-Score Bollinger Breakout Detector

Logic:
1. Watchlist Filter: Close > BB_Upper on 5m, 15m, 45m.
2. Strong Signal Validation: Close > BB_Upper on 1h AND 4h.
3. L-Score Calculation:
   - +1 for each timeframe (12h, 1d, 2d, 6d) where Close > BB_Upper.
   - Valid Trade ONLY if L_Score < 5.
   
Interpretation:
- L=0: No major timeframe confirmation (weak).
- L=1..4: Strong trend alignment without total exhaustion.
- L=5: Total extension (high risk of reversal/exhaustion).
"""

import asyncio
import duckdb
import structlog
from typing import List, Dict, Optional
from dataclasses import dataclass
from datetime import datetime

logger = structlog.get_logger()

@dataclass
class SignalResult:
    symbol: str
    timestamp: datetime
    l_score: int
    is_watchlist: bool  # 5m, 15m, 45m > BB
    is_strong_signal: bool  # + 1h, 4h > BB
    details: Dict[str, bool]  # Map of timeframe -> is_above_bb
    recommendation: str  # "BUY", "WATCH", "AVOID"

class LScoreStrategy:
    def __init__(self, db_path: str = "market_data.duckdb"):
        self.db_path = db_path
        self.timeframes_major = ["12h", "1d", "2d", "6d"]
        self.timeframes_short = ["5m", "15m", "45m"]
        self.timeframes_validation = ["1h", "4h"]

    def _get_connection(self):
        return duckdb.connect(self.db_path)

    async def analyze_symbol(self, symbol: str, last_n_candles: int = 5) -> Optional[SignalResult]:
        """
        Analyzes a single symbol based on the L-Score logic.
        Fetches the latest closed candle for all required timeframes.
        """
        try:
            conn = self._get_connection()
            
            # Dictionary to store status: True if Close > BB_Upper
            status_map = {}
            
            all_timeframes = self.timeframes_short + self.timeframes_validation + self.timeframes_major
            
            for tf in all_timeframes:
                table_name = f"indicators_bbands_{tf}"
                
                # Query the latest closed candle (excluding the very last one if it's incomplete, 
                # but assuming our pipeline marks closed candles or we take the last available)
                # We order by open_time DESC and limit 1 to get the latest finished candle
                query = f"""
                    SELECT close, bb_upper, open_time
                    FROM {table_name}
                    WHERE symbol = ?
                    ORDER BY open_time DESC
                    LIMIT 1
                """
                
                result = conn.execute(query, [symbol]).fetchone()
                
                if result:
                    close_price, bb_upper, open_time = result
                    is_above = close_price > bb_upper
                    status_map[tf] = is_above
                else:
                    logger.warning("No data found for timeframe", symbol=symbol, timeframe=tf)
                    status_map[tf] = False
            
            conn.close()

            # 1. Check Watchlist Condition (5m, 15m, 45m)
            watchlist_condition = all(status_map.get(tf, False) for tf in self.timeframes_short)
            
            if not watchlist_condition:
                return None  # Not even in watchlist

            # 2. Check Strong Signal Validation (1h, 4h)
            strong_signal_condition = all(status_map.get(tf, False) for tf in self.timeframes_validation)
            
            if not strong_signal_condition:
                # It's in watchlist but lacks higher TF confirmation
                recommendation = "WATCH"
                is_strong = False
            else:
                is_strong = True
                
                # 3. Calculate L-Score
                l_score = 0
                for tf in self.timeframes_major:
                    if status_map.get(tf, False):
                        l_score += 1
                
                # Rule: L must be < 5
                if l_score < 5:
                    recommendation = "BUY"
                else:
                    recommendation = "AVOID" # L=5 means overextended
                    
            return SignalResult(
                symbol=symbol,
                timestamp=datetime.utcnow(),
                l_score=l_score if is_strong else 0,
                is_watchlist=watchlist_condition,
                is_strong_signal=strong_signal_condition,
                details=status_map,
                recommendation=recommendation
            )

        except Exception as e:
            logger.error("Error analyzing symbol", symbol=symbol, error=str(e))
            return None

    async def scan_market(self, symbols: List[str]) -> List[SignalResult]:
        """
        Scans a list of symbols and returns valid signals sorted by quality.
        """
        logger.info("Starting L-Score Market Scan", symbol_count=len(symbols))
        
        tasks = [self.analyze_symbol(sym) for sym in symbols]
        results = await asyncio.gather(*tasks)
        
        # Filter out None results and sort
        valid_signals = [r for r in results if r is not None]
        
        # Sort: BUY first, then by L-Score (lower is often safer entry in trend, or adjust logic)
        # Here we prioritize BUY recommendations
        valid_signals.sort(key=lambda x: (x.recommendation != "BUY", -x.l_score))
        
        buy_signals = [s for s in valid_signals if s.recommendation == "BUY"]
        watch_signals = [s for s in valid_signals if s.recommendation == "WATCH"]
        avoid_signals = [s for s in valid_signals if s.recommendation == "AVOID"]

        logger.info(
            "Scan Complete", 
            buy_count=len(buy_signals), 
            watch_count=len(watch_signals), 
            avoid_count=len(avoid_signals)
        )
        
        return valid_signals

    def print_report(self, signals: List[SignalResult]):
        """Prints a formatted report of the signals."""
        print("\n" + "="*80)
        print(f"{'SYMBOL':<10} | {'REC':<6} | {'L-SCORE':<7} | {'DETAILS (TF > BB)'}")
        print("="*80)
        
        for sig in signals:
            details_str = ", ".join([f"{tf}" for tf, is_above in sig.details.items() if is_above])
            if not details_str:
                details_str = "None"
            
            color_code = ""
            if sig.recommendation == "BUY":
                color_code = "\033[92m" # Green
            elif sig.recommendation == "AVOID":
                color_code = "\033[91m" # Red
            else:
                color_code = "\033[93m" # Yellow
            
            reset_code = "\033[0m"
            
            print(f"{color_code}{sig.symbol:<10} | {sig.recommendation:<6} | {sig.l_score:<7} | {details_str}{reset_code}")
        
        print("="*80 + "\n")
