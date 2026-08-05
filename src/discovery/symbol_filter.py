"""
Symbol Discovery Module - Binance Futures (USD-M)
Filters PERPETUAL USDT pairs with volume > 40M and onboardDate > 270 days
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any

import structlog

from api.client import BinanceAPIClient
from storage.postgres_repo import PostgresRepo

logger = structlog.get_logger()

ONBOARD_DAYS_THRESHOLD = 270
VOLUME_24H_THRESHOLD = 40_000_000  # 40M USDT


class SymbolFilter:
    """Discovers and filters eligible symbols for trading"""

    def __init__(self, api_client: BinanceAPIClient, db_repo: PostgresRepo):
        self.api_client = api_client
        self.db_repo = db_repo

    async def fetch_exchange_info(self) -> list[dict[str, Any]]:
        """
        Fetch exchange info and filter PERPETUAL USDT symbols
        Returns list of symbols with onboardDate > 270 days
        """
        log = logger.bind(action="fetch_exchange_info", status="STARTED")
        start_time = datetime.now(timezone.utc)

        try:
            response = await self.api_client.get("/fapi/v1/exchangeInfo")
            symbols_data = response.get("symbols", [])

            eligible_symbols = []
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=ONBOARD_DAYS_THRESHOLD)

            for symbol_info in symbols_data:
                # Filter PERPETUAL contracts
                if symbol_info.get("contractType") != "PERPETUAL":
                    continue

                # Filter USDT quote asset
                quote_asset = symbol_info.get("quoteAsset")
                if quote_asset != "USDT":
                    continue

                symbol = symbol_info.get("symbol")
                onboard_date_str = symbol_info.get("onboardDate")

                if not onboard_date_str:
                    log.warning(
                        "symbol_missing_onboard",
                        symbol=symbol,
                        duration_ms=(datetime.now(timezone.utc) - start_time).total_seconds() * 1000,
                    )
                    continue

                # Parse onboard date (milliseconds timestamp)
                onboard_timestamp = int(onboard_date_str)
                onboard_date = datetime.fromtimestamp(
                    onboard_timestamp / 1000, tz=timezone.utc
                )

                # Filter symbols older than 270 days
                if onboard_date < cutoff_date:
                    eligible_symbols.append(
                        {
                            "symbol": symbol,
                            "onboard_date": onboard_date,
                            "status": "ACTIVE",
                        }
                    )

            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            log.info(
                "exchange_info_filtered",
                total_symbols=len(symbols_data),
                eligible_count=len(eligible_symbols),
                threshold_days=ONBOARD_DAYS_THRESHOLD,
                duration_ms=duration_ms,
                status="SUCCESS",
            )

            return eligible_symbols

        except Exception as e:
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            log.error(
                "exchange_info_failed",
                error=str(e),
                error_type=type(e).__name__,
                duration_ms=duration_ms,
                status="FAILED",
            )
            raise

    async def fetch_24hr_ticker(self) -> dict[str, float]:
        """
        Fetch 24hr ticker data and filter symbols with quoteVolume > 40M
        Returns dict mapping symbol -> quoteVolume
        """
        log = logger.bind(action="fetch_24hr_ticker", status="STARTED")
        start_time = datetime.now(timezone.utc)

        try:
            response = await self.api_client.get("/fapi/v1/ticker/24hr")

            volume_map = {}
            high_volume_count = 0

            for ticker in response:
                symbol = ticker.get("symbol")
                quote_volume = float(ticker.get("quoteVolume", 0))

                if quote_volume > VOLUME_24H_THRESHOLD:
                    volume_map[symbol] = quote_volume
                    high_volume_count += 1

            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            log.info(
                "ticker_filtered",
                total_tickers=len(response),
                high_volume_count=high_volume_count,
                volume_threshold=VOLUME_24H_THRESHOLD,
                duration_ms=duration_ms,
                status="SUCCESS",
            )

            return volume_map

        except Exception as e:
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            log.error(
                "ticker_failed",
                error=str(e),
                error_type=type(e).__name__,
                duration_ms=duration_ms,
                status="FAILED",
            )
            raise

    async def discover_symbols(self) -> list[dict[str, Any]]:
        """
        Main discovery workflow:
        1. Fetch eligible symbols by onboard date
        2. Fetch 24h volume data
        3. Filter by volume threshold
        4. Save to PostgreSQL
        """
        log = logger.bind(action="discover_symbols", status="STARTED")
        start_time = datetime.now(timezone.utc)

        try:
            # Step 1: Get symbols by onboard date
            onboard_eligible = await self.fetch_exchange_info()
            onboard_symbols = {s["symbol"]: s for s in onboard_eligible}

            # Step 2: Get volume data
            volume_map = await self.fetch_24hr_ticker()

            # Step 3: Filter by both criteria
            final_symbols = []
            for symbol, onboard_data in onboard_symbols.items():
                if symbol in volume_map:
                    final_symbols.append(
                        {
                            "symbol": symbol,
                            "status": "ACTIVE",
                            "onboard_date": onboard_data["onboard_date"],
                            "volume_24h": volume_map[symbol],
                            "last_checked": datetime.now(timezone.utc),
                        }
                    )

            # Step 4: Save to PostgreSQL
            saved_count = 0
            for symbol_data in final_symbols:
                try:
                    await self.db_repo.upsert_active_symbol(symbol_data)
                    saved_count += 1
                except Exception as e:
                    log.error(
                        "symbol_save_failed",
                        symbol=symbol_data["symbol"],
                        error=str(e),
                        status="FAILED",
                    )

            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            log.info(
                "discovery_completed",
                onboard_eligible_count=len(onboard_eligible),
                volume_eligible_count=len(volume_map),
                final_count=len(final_symbols),
                saved_count=saved_count,
                duration_ms=duration_ms,
                status="SUCCESS",
            )

            return final_symbols

        except Exception as e:
            duration_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000
            log.error(
                "discovery_failed",
                error=str(e),
                error_type=type(e).__name__,
                duration_ms=duration_ms,
                status="FAILED",
            )
            raise


async def run_symbol_discovery(api_client: BinanceAPIClient, db_repo: PostgresRepo) -> list[dict[str, Any]]:
    """Convenience function to run symbol discovery"""
    filter_service = SymbolFilter(api_client, db_repo)
    return await filter_service.discover_symbols()
