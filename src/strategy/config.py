"""Configuration for L-Score Trading Strategy."""
from pydantic_settings import BaseSettings
from typing import List


class StrategyConfig(BaseSettings):
    """Configuration for L-Score strategy parameters."""
    
    # Timeframes required for initial watchlist entry
    watchlist_timeframes: List[str] = ["5m", "15m", "45m"]
    
    # Timeframes required for tradeable confirmation (Strong Signal)
    confirmation_timeframes: List[str] = ["1h", "4h"]
    
    # Timeframes used for L-Score calculation
    l_score_timeframes: List[str] = ["12h", "1d", "2d", "6d"]
    
    # Maximum L-Score allowed for entry (L < 5)
    max_l_score: int = 4
    
    # Bollinger Bands parameters
    bb_period: int = 20
    bb_std_dev: float = 2.0
    
    # Execution interval in seconds (5 minutes)
    execution_interval: int = 300
    
    class Config:
        env_prefix = "STRATEGY_"
