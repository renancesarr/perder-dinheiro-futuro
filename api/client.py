"""API Client module for Binance Futures with rate limiting and retry logic."""

import asyncio
from typing import Any, Optional
from aiohttp import ClientSession, ClientResponse, ClientError
import structlog

from .rate_limiter import BinanceRateLimiter


logger = structlog.get_logger()


class BinanceAPIClient:
    """
    Cliente HTTP assíncrono para a API da Binance Futures com:
    - Rate limiting (2400 weight/min)
    - Concorrência máxima de 5 requisições simultâneas
    - Retry com backoff exponencial para HTTP 429/418
    - Logging estruturado de todas as requisições
    """
    
    MAX_RETRIES = 5
    BASE_BACKOFF_SECONDS = 2
    
    def __init__(
        self,
        base_url: str,
        rate_limiter: Optional[BinanceRateLimiter] = None,
        max_concurrent_connections: int = 5
    ):
        """
        Inicializa o cliente API.
        
        Args:
            base_url: URL base da API (ex: https://fapi.binance.com)
            rate_limiter: Instância do BinanceRateLimiter (cria uma nova se None)
            max_concurrent_connections: Número máximo de conexões simultâneas
        """
        self.base_url = base_url.rstrip('/')
        self.rate_limiter = rate_limiter or BinanceRateLimiter()
        self.semaphore = asyncio.Semaphore(max_concurrent_connections)
        self._session: Optional[ClientSession] = None
    
    async def _get_session(self) -> ClientSession:
        """Retorna ou cria a sessão HTTP."""
        if self._session is None or self._session.closed:
            self._session = ClientSession()
        return self._session
    
    async def close(self) -> None:
        """Fecha a sessão HTTP."""
        if self._session and not self._session.closed:
            await self._session.close()
    
    async def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[dict[str, Any]] = None,
        weight: int = 1,
        symbol: Optional[str] = None,
        timeframe: Optional[str] = None
    ) -> dict[str, Any]:
        """
        Faz uma requisição HTTP à API da Binance.
        
        Args:
            method: Método HTTP (GET, POST, etc.)
            endpoint: Endpoint da API (ex: '/fapi/v1/klines')
            params: Parâmetros da query string
            weight: Peso da requisição para rate limiting
            symbol: Símbolo sendo consultado (para logging)
            timeframe: Timeframe sendo consultado (para logging)
        
        Returns:
            Dados da resposta como dicionário
        
        Raises:
            Exception: Se todas as tentativas de retry falharem
        """
        url = f"{self.base_url}{endpoint}"
        action = f"{method}_{endpoint}"
        
        for attempt in range(self.MAX_RETRIES):
            try:
                async with self.semaphore:
                    # Adquire permissão do rate limiter
                    await self.rate_limiter.acquire(weight)
                    
                    session = await self._get_session()
                    
                    log_context = {
                        "action": action,
                        "url": url,
                        "method": method,
                        "attempt": attempt + 1,
                    }
                    if symbol:
                        log_context["symbol"] = symbol
                    if timeframe:
                        log_context["timeframe"] = timeframe
                    
                    logger.debug("request_start", **log_context)
                    
                    async with session.request(
                        method=method,
                        url=url,
                        params=params,
                        timeout=None  # Timeout será tratado pelo retry
                    ) as response:
                        response_data = await response.json()
                        
                        # Verifica códigos de erro de rate limit
                        if response.status in [429, 418]:
                            retry_after = int(response.headers.get('Retry-After', self.BASE_BACKOFF_SECONDS * (2 ** attempt)))
                            log_context["status"] = "RATE_LIMITED"
                            log_context["retry_after"] = retry_after
                            logger.warning("rate_limit_hit", **log_context)
                            
                            if attempt < self.MAX_RETRIES - 1:
                                backoff_time = self.BASE_BACKOFF_SECONDS * (2 ** attempt)
                                await asyncio.sleep(backoff_time)
                                continue
                            else:
                                log_context["status"] = "FAILED"
                                logger.error("rate_limit_exceeded", **log_context)
                                raise Exception(f"Rate limit exceeded after {self.MAX_RETRIES} attempts")
                        
                        # Verifica outros erros HTTP
                        if response.status >= 400:
                            log_context["status"] = "FAILED"
                            log_context["http_status"] = response.status
                            logger.error("http_error", **log_context)
                            raise Exception(f"HTTP Error {response.status}: {response_data}")
                        
                        log_context["status"] = "SUCCESS"
                        logger.info("request_success", **log_context)
                        
                        return response_data
                        
            except ClientError as e:
                log_context["status"] = "FAILED"
                log_context["error"] = str(e)
                
                if attempt < self.MAX_RETRIES - 1:
                    backoff_time = self.BASE_BACKOFF_SECONDS * (2 ** attempt)
                    log_context["backoff_seconds"] = backoff_time
                    logger.warning("client_error_retry", **log_context)
                    await asyncio.sleep(backoff_time)
                else:
                    logger.error("client_error_exhausted", **log_context)
                    raise
            
            except asyncio.TimeoutError:
                log_context["status"] = "TIMEOUT"
                
                if attempt < self.MAX_RETRIES - 1:
                    backoff_time = self.BASE_BACKOFF_SECONDS * (2 ** attempt)
                    log_context["backoff_seconds"] = backoff_time
                    logger.warning("timeout_retry", **log_context)
                    await asyncio.sleep(backoff_time)
                else:
                    logger.error("timeout_exhausted", **log_context)
                    raise
        
        raise Exception(f"Max retries ({self.MAX_RETRIES}) exceeded")
    
    async def get(
        self,
        endpoint: str,
        params: Optional[dict[str, Any]] = None,
        weight: int = 1,
        symbol: Optional[str] = None,
        timeframe: Optional[str] = None
    ) -> dict[str, Any]:
        """Faz uma requisição GET."""
        return await self.request(
            method="GET",
            endpoint=endpoint,
            params=params,
            weight=weight,
            symbol=symbol,
            timeframe=timeframe
        )
    
    async def post(
        self,
        endpoint: str,
        params: Optional[dict[str, Any]] = None,
        weight: int = 1,
        symbol: Optional[str] = None,
        timeframe: Optional[str] = None
    ) -> dict[str, Any]:
        """Faz uma requisição POST."""
        return await self.request(
            method="POST",
            endpoint=endpoint,
            params=params,
            weight=weight,
            symbol=symbol,
            timeframe=timeframe
        )
