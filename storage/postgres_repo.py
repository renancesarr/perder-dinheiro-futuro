"""
PostgreSQL Repository for managing active symbols and klines data.
Implements upsert operations with ON CONFLICT DO UPDATE.
"""

import asyncpg
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
from structlog import get_logger

logger = get_logger()


class PostgresRepo:
    """Repository class for PostgreSQL database operations."""

    def __init__(self, dsn: str):
        self.dsn = dsn
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self, min_size: int = 5, max_size: int = 20) -> None:
        """Create connection pool."""
        self.pool = await asyncpg.create_pool(
            self.dsn,
            min_size=min_size,
            max_size=max_size,
            command_timeout=60,
        )
        logger.info("action", action="db_connect", status="success")

    async def disconnect(self) -> None:
        """Close connection pool."""
        if self.pool:
            await self.pool.close()
            logger.info("action", action="db_disconnect", status="success")

    async def upsert_active_symbol(
        self,
        symbol: str,
        status: str,
        onboard_date: datetime,
        volume_24h: float,
        first_eligible_timestamp: Optional[datetime] = None,
    ) -> None:
        """
        Upsert active symbol metadata.
        
        Args:
            symbol: Trading pair symbol (e.g., BTCUSDT)
            status: Symbol status (ACTIVE, FAILED, INACTIVE)
            onboard_date: Date when symbol was listed
            volume_24h: 24-hour trading volume in USDT
            first_eligible_timestamp: First daily candle with volume > 40M
        """
        if not self.pool:
            raise RuntimeError("Database connection not established")

        query = """
            INSERT INTO active_symbols 
                (symbol, status, onboard_date, volume_24h, first_eligible_timestamp, last_checked)
            VALUES ($1, $2, $3, $4, $5, NOW())
            ON CONFLICT (symbol) DO UPDATE SET
                status = EXCLUDED.status,
                volume_24h = EXCLUDED.volume_24h,
                first_eligible_timestamp = COALESCE(EXCLUDED.first_eligible_timestamp, active_symbols.first_eligible_timestamp),
                last_checked = NOW()
        """
        
        async with self.pool.acquire() as conn:
            await conn.execute(
                query,
                symbol,
                status,
                onboard_date,
                volume_24h,
                first_eligible_timestamp,
            )
        
        logger.debug(
            "upsert_active_symbol",
            symbol=symbol,
            status=status,
            action="upsert",
        )

    async def upsert_klines(
        self,
        table_name: str,
        records: List[Dict[str, Any]],
    ) -> int:
        """
        Bulk upsert klines data with ON CONFLICT DO UPDATE.
        
        Args:
            table_name: Target table (e.g., 'klines_5m', 'klines_1h')
            records: List of kline records with keys:
                symbol, open_time, open, high, low, close, volume,
                close_time, quote_volume, trades, taker_buy_volume,
                taker_buy_quote_volume, source
        
        Returns:
            Number of records inserted/updated
        """
        if not self.pool:
            raise RuntimeError("Database connection not established")
        
        if not records:
            return 0

        # Validate table name to prevent SQL injection
        valid_tables = [
            'klines_5m', 'klines_15m', 'klines_45m',
            'klines_1h', 'klines_4h', 'klines_12h',
            'klines_1d', 'klines_2d', 'klines_6d'
        ]
        if table_name not in valid_tables:
            raise ValueError(f"Invalid table name: {table_name}")

        query = f"""
            INSERT INTO {table_name} 
                (symbol, open_time, open, high, low, close, volume,
                 close_time, quote_volume, trades, taker_buy_volume,
                 taker_buy_quote_volume, source)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
            ON CONFLICT (symbol, open_time) DO UPDATE SET
                open = EXCLUDED.open,
                high = EXCLUDED.high,
                low = EXCLUDED.low,
                close = EXCLUDED.close,
                volume = EXCLUDED.volume,
                close_time = EXCLUDED.close_time,
                quote_volume = EXCLUDED.quote_volume,
                trades = EXCLUDED.trades,
                taker_buy_volume = EXCLUDED.taker_buy_volume,
                taker_buy_quote_volume = EXCLUDED.taker_buy_quote_volume,
                source = EXCLUDED.source
        """

        # Prepare batch data
        batch_data = []
        for record in records:
            batch_data.append((
                record['symbol'],
                record['open_time'],
                record['open'],
                record['high'],
                record['low'],
                record['close'],
                record['volume'],
                record['close_time'],
                record['quote_volume'],
                record['trades'],
                record['taker_buy_volume'],
                record['taker_buy_quote_volume'],
                record['source'],
            ))

        async with self.pool.acquire() as conn:
            async with conn.transaction():
                await conn.executemany(query, batch_data)

        logger.info(
            "upsert_klines",
            table=table_name,
            count=len(records),
            action="bulk_upsert",
            status="success",
        )

        return len(records)

    async def get_last_timestamp(
        self,
        symbol: str,
        table_name: str,
    ) -> Optional[datetime]:
        """
        Get the last recorded timestamp for a symbol in a specific table.
        
        Args:
            symbol: Trading pair symbol
            table_name: Source table name
        
        Returns:
            Last open_time timestamp or None if no records exist
        """
        if not self.pool:
            raise RuntimeError("Database connection not established")

        # Validate table name
        valid_tables = [
            'klines_5m', 'klines_15m', 'klines_45m',
            'klines_1h', 'klines_4h', 'klines_12h',
            'klines_1d', 'klines_2d', 'klines_6d'
        ]
        if table_name not in valid_tables:
            raise ValueError(f"Invalid table name: {table_name}")

        query = f"""
            SELECT MAX(open_time) as last_time
            FROM {table_name}
            WHERE symbol = $1
        """

        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, symbol)
            
            if row and row['last_time']:
                logger.debug(
                    "get_last_timestamp",
                    symbol=symbol,
                    table=table_name,
                    last_timestamp=row['last_time'],
                    action="query",
                )
                return row['last_time']
            else:
                logger.debug(
                    "get_last_timestamp",
                    symbol=symbol,
                    table=table_name,
                    action="query",
                    status="no_records",
                )
                return None

    async def get_first_eligible_timestamp(self, symbol: str) -> Optional[datetime]:
        """
        Get the first eligible timestamp for a symbol from active_symbols table.
        
        Args:
            symbol: Trading pair symbol
        
        Returns:
            First eligible timestamp or None
        """
        if not self.pool:
            raise RuntimeError("Database connection not established")

        query = """
            SELECT first_eligible_timestamp
            FROM active_symbols
            WHERE symbol = $1
        """

        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, symbol)
            
            if row and row['first_eligible_timestamp']:
                return row['first_eligible_timestamp']
            return None

    async def update_symbol_status(
        self,
        symbol: str,
        status: str,
    ) -> None:
        """
        Update the status of a symbol (e.g., to FAILED on error).
        
        Args:
            symbol: Trading pair symbol
            status: New status value
        """
        if not self.pool:
            raise RuntimeError("Database connection not established")

        query = """
            UPDATE active_symbols
            SET status = $1, last_checked = NOW()
            WHERE symbol = $2
        """

        async with self.pool.acquire() as conn:
            await conn.execute(query, status, symbol)

        logger.warning(
            "update_symbol_status",
            symbol=symbol,
            new_status=status,
            action="status_update",
        )

    async def get_active_symbols(self, status: str = 'ACTIVE') -> List[Dict[str, Any]]:
        """
        Get all active symbols with optional status filter.
        
        Args:
            status: Filter by status (default: ACTIVE)
        
        Returns:
            List of symbol records
        """
        if not self.pool:
            raise RuntimeError("Database connection not established")

        query = """
            SELECT symbol, status, onboard_date, volume_24h, 
                   first_eligible_timestamp, last_checked
            FROM active_symbols
            WHERE status = $1
            ORDER BY volume_24h DESC
        """

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, status)
            
            return [dict(row) for row in rows]

    async def get_klines_as_polars(self, symbol: str, timeframe: str) -> pl.DataFrame:
        """
        Obtém dados de klines do PostgreSQL e retorna como DataFrame Polars.
        Otimizado para leitura de grandes volumes de dados.
        """
        try:
            import polars as pl
        except ImportError:
            logger.error("Polars not installed")
            raise

        table_name = f"klines_{timeframe}"
        query = f"""
            SELECT open_time, open, high, low, close, volume, quote_volume, trades
            FROM {table_name}
            WHERE symbol = $1
            ORDER BY open_time ASC
        """
        
        if not self.pool:
            raise RuntimeError("Database connection not established")
            
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, symbol)
            
            if not rows:
                return pl.DataFrame()
            
            # Converter para lista de dicionários e depois para Polars
            data = [dict(row) for row in rows]
            df = pl.DataFrame(data)
            
            # Garantir tipos corretos
            df = df.with_columns([
                pl.col("open_time").cast(pl.Int64),
                pl.col("open").cast(pl.Float64),
                pl.col("high").cast(pl.Float64),
                pl.col("low").cast(pl.Float64),
                pl.col("close").cast(pl.Float64),
                pl.col("volume").cast(pl.Float64),
                pl.col("quote_volume").cast(pl.Float64),
                pl.col("trades").cast(pl.Int64),
            ])
            
            return df

    async def update_bbands_records(
        self, table_name: str, records: List[Dict[str, Any]]
    ) -> int:
        """
        Atualiza em lote as colunas de Bollinger Bands (bb_upper, bb_middle, bb_lower, bb_width).
        Usa UNNEST para bulk update eficiente.
        """
        if not records:
            return 0

        if not self.pool:
            raise RuntimeError("Database connection not established")

        # Extrair arrays de dados para UNNEST
        symbols = [r["symbol"] for r in records]
        open_times = [r["open_time"] for r in records]
        bb_uppers = [float(r["bb_upper"]) if r.get("bb_upper") is not None else None for r in records]
        bb_middles = [float(r["bb_middle"]) if r.get("bb_middle") is not None else None for r in records]
        bb_lowers = [float(r["bb_lower"]) if r.get("bb_lower") is not None else None for r in records]
        bb_widths = [float(r["bb_width"]) if r.get("bb_width") is not None else None for r in records]

        query = f"""
            UPDATE {table_name} AS t
            SET 
                bb_upper = u.bb_upper,
                bb_middle = u.bb_middle,
                bb_lower = u.bb_lower,
                bb_width = u.bb_width
            FROM UNNEST(
                $1::TEXT[], 
                $2::BIGINT[], 
                $3::NUMERIC[], 
                $4::NUMERIC[], 
                $5::NUMERIC[], 
                $6::NUMERIC[]
            ) AS u(symbol, open_time, bb_upper, bb_middle, bb_lower, bb_width)
            WHERE t.symbol = u.symbol AND t.open_time = u.open_time
        """
        
        async with self.pool.acquire() as conn:
            result = await conn.execute(
                query,
                symbols,
                open_times,
                bb_uppers,
                bb_middles,
                bb_lowers,
                bb_widths
            )
            # Retorna número de linhas afetadas (formato "UPDATE X")
            parts = result.split()
            return int(parts[1]) if len(parts) > 1 else 0
