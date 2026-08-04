"""
Task 22: Bollinger Bands Persistence Service

Calcula as Bandas de Bollinger para todos os timeframes e persiste diretamente
nas tabelas `klines_<tf>` do PostgreSQL, evitando recálculos futuros.
"""

import asyncio
import polars as pl
from typing import List, Optional
from datetime import datetime, timezone

from src.core.config import settings
from src.core.logger import get_logger
from src.storage.postgres_repo import PostgresRepo
from src.indicators.bollinger import BollingerBandsService

logger = get_logger(__name__)


class BBandsPersister:
    """
    Serviço dedicado a calcular e persistir Bandas de Bollinger no PostgreSQL.
    
    Fluxo:
    1. Lê dados brutos (OHLCV) do PostgreSQL ou DuckDB.
    2. Calcula BB (Upper, Middle, Lower, Width) usando Polars (performance).
    3. Atualiza as colunas correspondentes na tabela `klines_<timeframe>` via UPSERT.
    """

    def __init__(self, repo: PostgresRepo):
        self.repo = repo
        self.timeframes = ["5m", "15m", "45m", "1h", "4h", "12h", "1d", "2d", "6d"]
        # Parâmetros padrão das Bandas de Bollinger
        self.bb_period = 20
        self.bb_std_dev = 2.0

    async def calculate_and_persist_for_timeframe(
        self, symbol: str, timeframe: str
    ) -> int:
        """
        Calcula BB para um símbolo/timeframe específico e atualiza o banco.
        Retorna a quantidade de registros atualizados.
        """
        table_name = f"klines_{timeframe}"
        
        try:
            # 1. Obter últimos dados do PostgreSQL (apenas OHLCV necessários)
            # Nota: Em produção, pode-se otimizar lendo apenas janelas não calculadas
            df = await self.repo.get_klines_as_polars(symbol, timeframe)
            
            if df.is_empty():
                logger.warning("No data found", symbol=symbol, timeframe=timeframe)
                return 0

            # 2. Calcular Bandas de Bollinger com Polars
            # SMA (Middle)
            df = df.with_columns(
                pl.col("close").rolling_mean(window_size=self.bb_period).alias("bb_middle")
            )
            
            # StdDev
            df = df.with_columns(
                pl.col("close").rolling_std(window_size=self.bb_period).alias("bb_std")
            )
            
            # Upper, Lower, Width
            df = df.with_columns(
                (pl.col("bb_middle") + (self.bb_std_dev * pl.col("bb_std"))).alias("bb_upper"),
                (pl.col("bb_middle") - (self.bb_std_dev * pl.col("bb_std"))).alias("bb_lower"),
                ((pl.col("bb_upper") - pl.col("bb_lower")) / pl.col("bb_middle")).alias("bb_width")
            ).drop("bb_std")

            # Filtrar linhas onde o cálculo é válido (sem nulls no início da janela)
            df_valid = df.filter(pl.col("bb_middle").is_not_null())

            if df_valid.is_empty():
                logger.warning(
                    "Not enough data for BB calculation", 
                    symbol=symbol, 
                    timeframe=timeframe,
                    total_rows=len(df),
                    required=self.bb_period
                )
                return 0

            # 3. Preparar dados para update no PostgreSQL
            # Selecionar apenas colunas necessárias para o update
            records_to_update = df_valid.select([
                "symbol", "open_time", "bb_upper", "bb_middle", "bb_lower", "bb_width"
            ]).to_dicts()

            if not records_to_update:
                return 0

            # 4. Executar Bulk Update no PostgreSQL
            updated_count = await self.repo.update_bbands_records(
                table_name=table_name,
                records=records_to_update
            )

            logger.info(
                "BBands persisted successfully",
                symbol=symbol,
                timeframe=timeframe,
                records_updated=updated_count,
                status="SUCCESS"
            )
            
            return updated_count

        except Exception as e:
            logger.error(
                "Failed to persist BBands",
                symbol=symbol,
                timeframe=timeframe,
                error=str(e),
                status="FAILED",
                exc_info=True
            )
            # Atualizar status do símbolo se falhar criticamente
            await self.repo.update_symbol_status(symbol, "FAILED")
            return 0

    async def run_full_persistence(self, symbols: Optional[List[str]] = None):
        """
        Roda o cálculo e persistência para todos os símbolos e timeframes.
        Usa concorrência controlada para não sobrecarregar o DB.
        """
        if symbols is None:
            # Pegar todos os símbolos ativos
            active_symbols = await self.repo.get_active_symbols()
            symbols = [s['symbol'] for s in active_symbols]

        logger.info(
            "Starting BBands Persistence Pipeline",
            total_symbols=len(symbols),
            timeframes=len(self.timeframes)
        )

        semaphore = asyncio.Semaphore(10)  # Limite de concorrência

        async def process_symbol(sym: str):
            async with semaphore:
                tasks = [
                    self.calculate_and_persist_for_timeframe(sym, tf)
                    for tf in self.timeframes
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)
                
                total_updated = sum(r for r in results if isinstance(r, int))
                logger.debug(
                    "Symbol processing completed",
                    symbol=sym,
                    total_records_updated=total_updated
                )

        # Executar concorrentemente para todos os símbolos
        await asyncio.gather(*[process_symbol(s) for s in symbols])

        logger.info(
            "BBands Persistence Pipeline completed",
            status="SUCCESS"
        )
