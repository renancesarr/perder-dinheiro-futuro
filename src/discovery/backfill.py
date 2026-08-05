"""
Task 7: Deep Backfill (First Eligible Timestamp)

Identifica o primeiro timestamp onde um símbolo cruzou 40M de volume diário.
"""
import asyncio
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

import polars as pl
from structlog import get_logger

from core.config import settings
from core.logger import log_success, log_error, log_warning
from api.client import BinanceAPIClient
from storage.postgres_repo import PostgresRepo

logger = get_logger()

# Constantes
VOLUME_THRESHOLD = 40_000_000  # 40M USDT
TIMEFRAME_1D = "1d"


class DeepBackfillService:
    """Serviço para identificar o first_eligible_timestamp de cada símbolo."""

    def __init__(self, db_repo: PostgresRepo, api_client: BinanceAPIClient):
        self.db_repo = db_repo
        self.api_client = api_client

    async def process_symbol_backfill(self, symbol: str) -> bool:
        """
        Processa o deep backfill para um único símbolo.
        
        Returns:
            True se sucesso, False se falhou
        """
        start_time = datetime.now(timezone.utc)
        
        try:
            # 1. Obter informações do símbolo no banco
            symbol_info = await self.db_repo.get_symbol_info(symbol)
            
            if not symbol_info:
                log_warning(
                    f"Symbol {symbol} not found in active_symbols",
                    symbol=symbol,
                    action="deep_backfill",
                    status="SKIPPED"
                )
                return False
            
            onboard_date = symbol_info.get("onboard_date")
            first_eligible = symbol_info.get("first_eligible_timestamp")
            
            # Se já tem first_eligible_timestamp, pula
            if first_eligible:
                log_success(
                    f"Symbol {symbol} already has first_eligible_timestamp",
                    symbol=symbol,
                    action="deep_backfill",
                    status="SKIPPED",
                    duration_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000
                )
                return True
            
            # 2. Calcular data de início (onboard_date ou 2017-08-17)
            if onboard_date:
                start_date = datetime.fromtimestamp(onboard_date / 1000, tz=timezone.utc)
            else:
                # Default: 2017-08-17 (início da Binance Futures)
                start_date = datetime(2017, 8, 17, tzinfo=timezone.utc)
            
            log_warning(
                f"Starting deep backfill for {symbol} from {start_date}",
                symbol=symbol,
                action="deep_backfill",
                status="STARTED"
            )
            
            # 3. Baixar histórico 1d desde onboard_date até agora
            klines_data = await self._fetch_all_daily_klines(symbol, start_date)
            
            if not klines_data:
                log_error(
                    f"No daily klines found for {symbol}",
                    symbol=symbol,
                    action="deep_backfill",
                    status="FAILED"
                )
                return False
            
            # 4. Converter para Polars DataFrame
            df = pl.DataFrame(klines_data)
            
            # 5. Encontrar primeiro candle com quote_volume >= 40M
            eligible_rows = df.filter(pl.col("quote_volume") >= VOLUME_THRESHOLD)
            
            if eligible_rows.is_empty():
                log_warning(
                    f"Symbol {symbol} never reached 40M daily volume",
                    symbol=symbol,
                    action="deep_backfill",
                    status="NO_ELIGIBLE_VOLUME"
                )
                # Marca como elegível desde o primeiro candle disponível
                first_candle = df.sort("open_time").row(0, named=True)
                first_eligible_ts = first_candle["open_time"]
            else:
                # Pega o primeiro timestamp elegível
                first_eligible_row = eligible_rows.sort("open_time").row(0, named=True)
                first_eligible_ts = first_eligible_row["open_time"]
            
            # 6. Atualizar no banco de dados
            await self.db_repo.update_first_eligible_timestamp(symbol, first_eligible_ts)
            
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            
            log_success(
                f"Deep backfill completed for {symbol}. First eligible: {datetime.fromtimestamp(first_eligible_ts/1000, tz=timezone.utc)}",
                symbol=symbol,
                action="deep_backfill",
                status="SUCCESS",
                duration_ms=duration_ms
            )
            
            return True
            
        except Exception as e:
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            
            log_error(
                f"Deep backfill failed for {symbol}: {str(e)}",
                symbol=symbol,
                action="deep_backfill",
                status="FAILED",
                duration_ms=duration_ms
            )
            
            # Atualiza status do símbolo para FAILED
            await self.db_repo.update_symbol_status(symbol, "FAILED")
            return False

    async def _fetch_all_daily_klines(
        self, 
        symbol: str, 
        start_date: datetime
    ) -> List[Dict[str, Any]]:
        """
        Baixa todas as klines diárias desde start_date até agora.
        Usa paginação automática com limit=1500.
        """
        all_klines = []
        current_start = int(start_date.timestamp() * 1000)
        now = int(datetime.now(timezone.utc).timestamp() * 1000)
        
        while current_start < now:
            try:
                params = {
                    "symbol": symbol,
                    "interval": TIMEFRAME_1D,
                    "startTime": current_start,
                    "limit": 1500
                }
                
                response = await self.api_client.get(
                    "/fapi/v1/klines",
                    params=params,
                    symbol=symbol,
                    timeframe=TIMEFRAME_1D,
                    action="deep_backfill_fetch"
                )
                
                if not response or not isinstance(response, list):
                    break
                
                # Converte formato Binance para nosso schema
                for kline in response:
                    kline_data = {
                        "symbol": symbol,
                        "open_time": kline[0],
                        "open": float(kline[1]),
                        "high": float(kline[2]),
                        "low": float(kline[3]),
                        "close": float(kline[4]),
                        "volume": float(kline[5]),
                        "close_time": kline[6],
                        "quote_volume": float(kline[7]),
                        "trades": int(kline[8]),
                        "taker_buy_volume": float(kline[9]),
                        "taker_buy_quote_volume": float(kline[10]),
                        "source": "BINANCE_API"
                    }
                    all_klines.append(kline_data)
                
                # Avança para próximo batch
                if len(response) < 1500:
                    break
                    
                last_kline = response[-1]
                current_start = last_kline[6] + 1  # close_time + 1ms
                
            except Exception as e:
                log_error(
                    f"Error fetching daily klines for {symbol}: {str(e)}",
                    symbol=symbol,
                    action="deep_backfill_fetch",
                    status="ERROR"
                )
                break
        
        return all_klines

    async def run_backfill_for_all_symbols(self) -> Dict[str, Any]:
        """
        Roda o deep backfill para todos os símbolos que precisam.
        
        Returns:
            Estatísticas da execução
        """
        start_time = datetime.now(timezone.utc)
        
        # Busca símbolos sem first_eligible_timestamp
        symbols_to_process = await self.db_repo.get_symbols_without_eligible_timestamp()
        
        if not symbols_to_process:
            log_success(
                "All symbols already have first_eligible_timestamp",
                action="deep_backfill_all",
                status="SKIPPED"
            )
            return {"processed": 0, "success": 0, "failed": 0, "skipped": 0}
        
        total = len(symbols_to_process)
        log_warning(
            f"Starting deep backfill for {total} symbols",
            action="deep_backfill_all",
            status="STARTED",
            count=total
        )
        
        results = {"processed": 0, "success": 0, "failed": 0, "skipped": 0}
        
        # Processa símbolos com concorrência controlada
        semaphore = asyncio.Semaphore(5)
        
        async def process_with_semaphore(symbol_row):
            async with semaphore:
                symbol = symbol_row["symbol"]
                success = await self.process_symbol_backfill(symbol)
                results["processed"] += 1
                if success:
                    results["success"] += 1
                else:
                    results["failed"] += 1
        
        tasks = [process_with_semaphore(row) for row in symbols_to_process]
        await asyncio.gather(*tasks, return_exceptions=True)
        
        duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
        
        log_success(
            f"Deep backfill completed: {results['success']}/{total} successful",
            action="deep_backfill_all",
            status="COMPLETED",
            duration_ms=duration_ms,
            **results
        )
        
        return results


async def run_deep_backfill():
    """Função principal para executar o deep backfill."""
    db_repo = PostgresRepo()
    api_client = BinanceAPIClient()
    
    await db_repo.initialize()
    await api_client.initialize()
    
    try:
        service = DeepBackfillService(db_repo, api_client)
        results = await service.run_backfill_for_all_symbols()
        return results
    finally:
        await db_repo.close()
        await api_client.close()


if __name__ == "__main__":
    asyncio.run(run_deep_backfill())
