from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Configurações do projeto carregadas via variáveis de ambiente."""

    # Binance API
    BINANCE_API_URL: str = Field(
        default="https://fapi.binance.com",
        description="URL base da API Binance Futures"
    )
    BINANCE_WS_URL: str = Field(
        default="wss://fstream.binance.com",
        description="URL base do WebSocket Binance Futures"
    )

    # PostgreSQL
    POSTGRES_DSN: str = Field(
        default="postgresql://user:password@localhost:5432/perder_dinheiro",
        description="Connection string do PostgreSQL"
    )

    # Rate Limiting
    RATE_LIMIT_WEIGHT_PER_MIN: int = Field(
        default=2400,
        description="Peso máximo por minuto na API Binance"
    )
    MAX_CONCURRENT_CONNECTIONS: int = Field(
        default=5,
        description="Número máximo de conexões simultâneas"
    )

    # Discovery Filters
    MIN_VOLUME_24H: float = Field(
        default=40_000_000.0,
        description="Volume mínimo em 24h (quote volume) para considerar um símbolo"
    )
    MIN_ONBOARD_DAYS: int = Field(
        default=270,
        description="Dias mínimos desde a listagem do símbolo"
    )

    # Epoch de Alinhamento para timeframes derivados
    ALIGNMENT_EPOCH: str = Field(
        default="2017-01-01T00:00:00Z",
        description="Epoch de alinhamento para agregações de timeframes não-padrão"
    )

    # Paths
    DATA_EXPORT_PATH: str = Field(
        default="./data_export",
        description="Caminho para exportação de dados Parquet"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()
