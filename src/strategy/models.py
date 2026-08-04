"""Data models for L-Score trading signals."""
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional


class SignalSymbol(BaseModel):
    """Represents a symbol in the L-Score strategy."""
    symbol: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    
    # Watchlist status (5m, 15m, 45m above BB Upper)
    is_in_watchlist: bool = False
    
    # Tradeable status (1h, 4h also above BB Upper)
    is_tradeable: bool = False
    
    # Individual timeframe status
    tf_5m_above: bool = False
    tf_15m_above: bool = False
    tf_45m_above: bool = False
    tf_1h_above: bool = False
    tf_4h_above: bool = False
    tf_12h_above: bool = False
    tf_1d_above: bool = False
    tf_2d_above: bool = False
    tf_6d_above: bool = False
    
    # L-Score calculation
    l_score: int = 0
    
    # Metadata
    last_price: Optional[float] = None
    bb_upper_5m: Optional[float] = None
    
    def calculate_l_score(self) -> int:
        """Calculate L-Score based on higher timeframes."""
        score = 0
        if self.tf_12h_above:
            score += 1
        if self.tf_1d_above:
            score += 1
        if self.tf_2d_above:
            score += 1
        if self.tf_6d_above:
            score += 1
        self.l_score = score
        return score
    
    def update_status(self):
        """Update watchlist and tradeable status based on timeframe conditions."""
        # Watchlist: 5m, 15m, 45m above BB Upper
        self.is_in_watchlist = all([
            self.tf_5m_above,
            self.tf_15m_above,
            self.tf_45m_above
        ])
        
        # Tradeable: Watchlist + 1h, 4h above BB Upper
        self.is_tradeable = self.is_in_watchlist and all([
            self.tf_1h_above,
            self.tf_4h_above
        ])
        
        # Calculate L-Score
        self.calculate_l_score()


class StrategySnapshot(BaseModel):
    """Snapshot of strategy state at a given time."""
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    total_symbols: int = 0
    watchlist_count: int = 0
    tradeable_count: int = 0
    l0_count: int = 0
    l1_count: int = 0
    l2_count: int = 0
    l3_count: int = 0
    l4_count: int = 0
    trend_direction: str = "NEUTRAL"  # UP, DOWN, NEUTRAL
