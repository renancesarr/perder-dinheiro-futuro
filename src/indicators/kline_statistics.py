"""
Task 21: Kline Statistics Engine (Polars + DuckDB)

Calcula estatísticas históricas para cada símbolo e timeframe:
- Janela Completa (K): Todos os dados disponíveis
- Janela Metade (K/2): Últimos 50% dos dados
- Janela Quarto (K/4): Últimos 25% dos dados

Métricas calculadas:
- avg_price: Média dos preços de fechamento (close)
- max_variation: Variação máxima (Max High - Min Low)
- min_variation: Variação mínima interna (Min High - Max Low) ou range mínimo observado

Os resultados são salvos no PostgreSQL para evitar recálculos.
"""

import polars as pl
import duckdb
import asyncpg
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from src.core.logger import get_logger
from src.core.config import settings
from src.storage.postgres_repo import PostgresRepo

logger = get_logger(__name__)

TIMEFRAMES = ["5m", "15m", "45m", "1h", "4h", "12h", "1d", "2d", "6d"]


class KlineStatisticsEngine:
    def __init__(self, postgres_repo: PostgresRepo, duckdb_conn: Optional[duckdb.DuckDBPyConnection] = None):
        self.repo = postgres_repo
        self.duckdb_conn = duckdb_conn or duckdb.connect(":memory:")
        # Configurar views do DuckDB se ainda não existirem
        self._setup_duckdb_views()

    def _setup_duckdb_views(self):
        """Garante que as views do DuckDB estão configuradas para ler os Parquets."""
        try:
            # Tenta configurar as views. Se já existirem, ignora o erro.
            for tf in TIMEFRAMES:
                table_name = f"klines_{tf}"
                path_pattern = f"./data_export/{table_name}/**/*.parquet"
                # Cria view se não existir
                self.duckdb_conn.execute(f"""
                    CREATE OR REPLACE VIEW v_{table_name} AS
                    SELECT * FROM read_parquet('{path_pattern}', hive_partitioning=1)
                """)
            logger.info("DuckDB views configured for statistics calculation.")
        except Exception as e:
            logger.warning(f"Could not setup some DuckDB views (might already exist): {e}")

    def calculate_symbol_stats(self, symbol: str, timeframe: str) -> Optional[Dict[str, Any]]:
        """
        Calcula as estatísticas para um símbolo e timeframe específicos.
        Retorna um dicionário com as métricas ou None se não houver dados.
        """
        table_name = f"klines_{timeframe}"
        
        try:
            # Query otimizada no DuckDB para pegar agregados globais e das janelas
            # Usamos subqueries para calcular K, K/2 e K/4 em uma única passada lógica
            query = f"""
            WITH base_data AS (
                SELECT 
                    close, high, low, open_time
                FROM v_{table_name}
                WHERE symbol = '{symbol}'
                ORDER BY open_time ASC
            ),
            totals AS (
                SELECT 
                    COUNT(*) as total_count,
                    AVG(close) as all_avg,
                    MAX(high) - MIN(low) as all_max_var,
                    MIN(high) - MAX(low) as all_min_var
                FROM base_data
            ),
            half_data AS (
                SELECT 
                    COUNT(*) as half_count,
                    AVG(close) as half_avg,
                    MAX(high) - MIN(low) as half_max_var,
                    MIN(high) - MAX(low) as half_min_var
                FROM (
                    SELECT * FROM base_data 
                    ORDER BY open_time DESC 
                    LIMIT (SELECT CEIL(total_count / 2.0) FROM totals)
                )
            ),
            quarter_data AS (
                SELECT 
                    COUNT(*) as quarter_count,
                    AVG(close) as quarter_avg,
                    MAX(high) - MIN(low) as quarter_max_var,
                    MIN(high) - MAX(low) as quarter_min_var
                FROM (
                    SELECT * FROM base_data 
                    ORDER BY open_time DESC 
                    LIMIT (SELECT CEIL(total_count / 4.0) FROM totals)
                )
            )
            SELECT 
                t.total_count, t.all_avg, t.all_max_var, t.all_min_var,
                h.half_count, h.half_avg, h.half_max_var, h.half_min_var,
                q.quarter_count, q.quarter_avg, q.quarter_max_var, q.quarter_min_var
            FROM totals t, half_data h, quarter_data q
            """
            
            result = self.duckdb_conn.execute(query).fetchone()
            
            if not result or result[0] == 0:
                return None

            # Mapear resultado
            stats = {
                "symbol": symbol,
                "timeframe": timeframe,
                "all_count": int(result[0]),
                "all_avg_price": float(result[1]) if result[1] else 0.0,
                "all_max_variation": float(result[2]) if result[2] else 0.0,
                "all_min_variation": float(result[3]) if result[3] else 0.0,
                
                "half_count": int(result[4]),
                "half_avg_price": float(result[5]) if result[5] else 0.0,
                "half_max_variation": float(result[6]) if result[6] else 0.0,
                "half_min_variation": float(result[7]) if result[7] else 0.0,
                
                "quarter_count": int(result[8]),
                "quarter_avg_price": float(result[9]) if result[9] else 0.0,
                "quarter_max_variation": float(result[10]) if result[10] else 0.0,
                "quarter_min_variation": float(result[11]) if result[11] else 0.0,
            }
            
            return stats

        except Exception as e:
            logger.error(f"Error calculating stats for {symbol} {timeframe}: {e}", status="FAILED")
            return None

    async def run_statistics_pipeline(self, symbols: List[str]):
        """
        Executa o cálculo de estatísticas para todos os símbolos e timeframes.
        Salva os resultados no PostgreSQL (UPSERT).
        """
        logger.info(f"Starting Kline Statistics Pipeline for {len(symbols)} symbols.", action="STATS_START")
        
        processed = 0
        errors = 0
        
        # Conexão assíncrona para upsert
        async with await self.repo.pool.acquire() as conn:
            for symbol in symbols:
                for tf in TIMEFRAMES:
                    stats = self.calculate_symbol_stats(symbol, tf)
                    
                    if stats:
                        try:
                            await self._upsert_statistics(conn, stats)
                            processed += 1
                        except Exception as e:
                            logger.error(f"Failed to save stats for {symbol} {tf}: {e}")
                            errors += 1
                    else:
                        # Log debug se não houver dados suficientes
                        pass # logger.debug(f"No data for {symbol} {tf}")

        logger.info(
            f"Statistics Pipeline Finished. Processed: {processed}, Errors: {errors}",
            action="STATS_END",
            status="SUCCESS" if errors == 0 else "PARTIAL"
        )

    async def _upsert_statistics(self, conn: asyncpg.Connection, stats: Dict[str, Any]):
        """Insere ou atualiza as estatísticas no PostgreSQL."""
        query = """
        INSERT INTO kline_statistics (
            symbol, timeframe,
            all_count, all_avg_price, all_max_variation, all_min_variation,
            half_count, half_avg_price, half_max_variation, half_min_variation,
            quarter_count, quarter_avg_price, quarter_max_variation, quarter_min_variation,
            calculated_at
        ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, NOW())
        ON CONFLICT (symbol, timeframe) DO UPDATE SET
            all_count = EXCLUDED.all_count,
            all_avg_price = EXCLUDED.all_avg_price,
            all_max_variation = EXCLUDED.all_max_variation,
            all_min_variation = EXCLUDED.all_min_variation,
            half_count = EXCLUDED.half_count,
            half_avg_price = EXCLUDED.half_avg_price,
            half_max_variation = EXCLUDED.half_max_variation,
            half_min_variation = EXCLUDED.half_min_variation,
            quarter_count = EXCLUDED.quarter_count,
            quarter_avg_price = EXCLUDED.quarter_avg_price,
            quarter_max_variation = EXCLUDED.quarter_max_variation,
            quarter_min_variation = EXCLUDED.quarter_min_variation,
            calculated_at = NOW()
        """
        await conn.execute(
            query,
            stats["symbol"], stats["timeframe"],
            stats["all_count"], stats["all_avg_price"], stats["all_max_variation"], stats["all_min_variation"],
            stats["half_count"], stats["half_avg_price"], stats["half_max_variation"], stats["half_min_variation"],
            stats["quarter_count"], stats["quarter_avg_price"], stats["quarter_max_variation"], stats["quarter_min_variation"]
        )
