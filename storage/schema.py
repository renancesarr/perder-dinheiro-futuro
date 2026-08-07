"""
Database Schema Initialization for Binance Futures Data Pipeline.
Creates tables: active_symbols, klines_5m, klines_1h, klines_1d
"""
import asyncio
import asyncpg
from src.core.config import settings
from src.core.logger import get_logger

logger = get_logger()

# DDL Statements
DDL_STATEMENTS = [
    # Table: active_symbols
    """
    CREATE TABLE IF NOT EXISTS active_symbols (
        symbol VARCHAR(20) PRIMARY KEY,
        status VARCHAR(20) DEFAULT 'ACTIVE',
        onboard_date TIMESTAMPTZ NOT NULL,
        volume_24h NUMERIC(30, 8) DEFAULT 0,
        first_eligible_timestamp TIMESTAMPTZ,
        last_checked TIMESTAMPTZ DEFAULT NOW()
    );
    """,
    
    # Table: klines_5m
    """
    CREATE TABLE IF NOT EXISTS klines_5m (
        symbol VARCHAR(20) NOT NULL,
        open_time TIMESTAMPTZ NOT NULL,
        open NUMERIC(30, 8) NOT NULL,
        high NUMERIC(30, 8) NOT NULL,
        low NUMERIC(30, 8) NOT NULL,
        close NUMERIC(30, 8) NOT NULL,
        volume NUMERIC(30, 8) NOT NULL,
        close_time TIMESTAMPTZ NOT NULL,
        quote_volume NUMERIC(30, 8) NOT NULL,
        trades INTEGER NOT NULL,
        taker_buy_volume NUMERIC(30, 8) NOT NULL,
        taker_buy_quote_volume NUMERIC(30, 8) NOT NULL,
        source VARCHAR(50) NOT NULL DEFAULT 'BINANCE_API',
        PRIMARY KEY (symbol, open_time)
    );
    """,
    
    # Table: klines_1h
    """
    CREATE TABLE IF NOT EXISTS klines_1h (
        symbol VARCHAR(20) NOT NULL,
        open_time TIMESTAMPTZ NOT NULL,
        open NUMERIC(30, 8) NOT NULL,
        high NUMERIC(30, 8) NOT NULL,
        low NUMERIC(30, 8) NOT NULL,
        close NUMERIC(30, 8) NOT NULL,
        volume NUMERIC(30, 8) NOT NULL,
        close_time TIMESTAMPTZ NOT NULL,
        quote_volume NUMERIC(30, 8) NOT NULL,
        trades INTEGER NOT NULL,
        taker_buy_volume NUMERIC(30, 8) NOT NULL,
        taker_buy_quote_volume NUMERIC(30, 8) NOT NULL,
        source VARCHAR(50) NOT NULL DEFAULT 'BINANCE_API',
        PRIMARY KEY (symbol, open_time)
    );
    """,
    
    # Table: klines_1d
    """
    CREATE TABLE IF NOT EXISTS klines_1d (
        symbol VARCHAR(20) NOT NULL,
        open_time TIMESTAMPTZ NOT NULL,
        open NUMERIC(30, 8) NOT NULL,
        high NUMERIC(30, 8) NOT NULL,
        low NUMERIC(30, 8) NOT NULL,
        close NUMERIC(30, 8) NOT NULL,
        volume NUMERIC(30, 8) NOT NULL,
        close_time TIMESTAMPTZ NOT NULL,
        quote_volume NUMERIC(30, 8) NOT NULL,
        trades INTEGER NOT NULL,
        taker_buy_volume NUMERIC(30, 8) NOT NULL,
        taker_buy_quote_volume NUMERIC(30, 8) NOT NULL,
        source VARCHAR(50) NOT NULL DEFAULT 'BINANCE_API',
        PRIMARY KEY (symbol, open_time)
    );
    """,
    
    # Create indexes for performance
    """
    CREATE INDEX IF NOT EXISTS idx_klines_5m_symbol ON klines_5m(symbol);
    CREATE INDEX IF NOT EXISTS idx_klines_5m_open_time ON klines_5m(open_time DESC);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_klines_1h_symbol ON klines_1h(symbol);
    CREATE INDEX IF NOT EXISTS idx_klines_1h_open_time ON klines_1h(open_time DESC);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_klines_1d_symbol ON klines_1d(symbol);
    CREATE INDEX IF NOT EXISTS idx_klines_1d_open_time ON klines_1d(open_time DESC);
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_active_symbols_status ON active_symbols(status);
    CREATE INDEX IF NOT EXISTS idx_active_symbols_onboard_date ON active_symbols(onboard_date);
    """
]


async def init_database():
    """Initialize database schema."""
    conn = None
    try:
        logger.info("database_init", action="connecting", status="STARTED")
        
        conn = await asyncpg.connect(settings.POSTGRES_DSN)
        
        for i, ddl in enumerate(DDL_STATEMENTS):
            table_name = "multiple" if i < 4 else f"index_{i-3}"
            await conn.execute(ddl)
            logger.info(
                "schema_created",
                action="execute_ddl",
                status="SUCCESS",
                table=table_name
            )
        
        logger.info("database_init", action="completed", status="SUCCESS")
        
    except Exception as e:
        logger.error(
            "database_init",
            action="connecting",
            status="FAILED",
            error=str(e)
        )
        raise
    finally:
        if conn:
            await conn.close()


if __name__ == "__main__":
    asyncio.run(init_database())
