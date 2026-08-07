"""Rate Limiter module for Binance API."""

from aiolimiter import AsyncLimiter


class BinanceRateLimiter:
    """
    Gerenciador de rate limiting para a API da Binance Futures.
    
    Limites da Binance Futures (USD-M):
    - 2400 weight por minuto
    - Cada requisição tem um peso diferente dependendo do endpoint
    """
    
    def __init__(self, weight_limit: int = 2400, period_seconds: int = 60):
        """
        Inicializa o rate limiter.
        
        Args:
            weight_limit: Peso máximo permitido no período
            period_seconds: Período em segundos (padrão: 60)
        """
        self.limiter = AsyncLimiter(weight_limit, period_seconds)
        self._weight_limit = weight_limit
        self._period_seconds = period_seconds
    
    async def acquire(self, weight: int = 1) -> None:
        """
        Adquire permissão para fazer uma requisição com o peso especificado.
        
        Args:
            weight: Peso da requisição (padrão: 1)
        """
        await self.limiter.acquire()
    
    @property
    def max_weight(self) -> int:
        """Retorna o peso máximo configurado."""
        return self._weight_limit
    
    @property
    def period(self) -> int:
        """Retorna o período em segundos."""
        return self._period_seconds
