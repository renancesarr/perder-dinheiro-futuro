# L-Score Trading Strategy

Sistema completo de trading algorítmico para criptomoedas, implementando uma estratégia baseada em cascata de timeframes, Bollinger Bands e estatísticas históricas.

## Quick Start

### 1. Instalação Rápida

```bash
# Clonar repositório
cd /workspace

# Criar ambiente virtual
python -m venv venv
source venv/bin/activate

# Instalar dependências
pip install -r requirements.txt

# Configurar variáveis de ambiente
cp .env.example .env

# Subir PostgreSQL
docker-compose up -d postgres
```

### 2. Rodar Backtest

```bash
# Backtest simples (últimos 30 dias)
python src/backtest/run_backtest.py --symbol BTCUSDT --days 30

# Backtest com parâmetros customizados
python src/backtest/run_backtest.py \
    --symbol ETHUSDT \
    --start-date 2024-01-01 \
    --end-date 2024-01-31 \
    --capital 50000 \
    --verbose
```

### 3. Ver Resultados

Os resultados são salvos em `./backtest_results/`:
- JSON detalhado com todos os trades
- CSV com resumo diário

## Documentação Completa

| Documento | Descrição |
|-----------|-----------|
| [INSTALL.md](./INSTALL.md) | Guia completo de instalação e configuração |
| [BACKTEST_GUIDE.md](./BACKTEST_GUIDE.md) | Como rodar backtests e interpretar resultados |
| [RELEASE_NOTES.md](./RELEASE_NOTES.md) | Arquitetura do sistema e notas de versão |

## Funcionalidades Principais

### 🎯 Estratégia L-Score
- Filtragem por múltiplos timeframes (5m, 15m, 45m, 1h, 4h, 12h, 1d)
- Cálculo de score baseado em rompimento de Bollinger Bands
- Sistema de watchlist dinâmica

### ⚡ Entry Trigger Engine (Task 23)
- **Cascata de Timeframes**: Sinal válido apenas se 5m, 15m, 45m estiverem OK
- **Multiplicadores de Posição**: x1 (1h), x2 (4h), x3 (12h), x4 (1d)
- **Circuit Breaker**: Proteção anti-liquidação usando avg_max_variation
- **Reavaliação**: Posições reavaliadas a cada 15 minutos

### 📊 Backtesting Module (Task 24)
- Simulação barra por barra
- Aplicação estrita das regras de entrada
- Cálculo de P&L, Drawdown, Sharpe Ratio, Win Rate
- Registro de ordens bloqueadas pelo Circuit Breaker
- Export em JSON e CSV

### 🔄 Pipeline de Dados
- Coleta assíncrona da Binance WebSocket
- Processamento com Polars
- Armazenamento em PostgreSQL + DuckDB/Parquet

## Estrutura do Projeto

```
/workspace
├── src/
│   ├── api/           # Cliente Binance
│   ├── core/          # Configurações
│   ├── indicators/    # Bollinger Bands, Estatísticas
│   ├── pipeline/      # Pipeline de dados
│   ├── strategy/      # L-Score, Entry Engine
│   └── backtest/      # Backtest Engine
├── docker-compose.yml
├── .env.example
├── INSTALL.md
├── BACKTEST_GUIDE.md
└── RELEASE_NOTES.md
```

## Requisitos

- Python 3.9+
- Docker e Docker Compose
- PostgreSQL 15+
- Conta Binance (API Key para dados)

## Exemplo de Uso

```python
from src.strategy.entry_engine import EntryTriggerEngine
from src.backtest.engine import BacktestEngine

# Configurar Entry Engine
entry_engine = EntryTriggerEngine(
    base_entry_value=100,
    leverage=10,
    reevaluation_interval_minutes=15
)

# Configurar Backtest
backtest = BacktestEngine(
    base_entry_value=100,
    leverage=10,
    stop_loss_pct=0.02,
    take_profit_pct=0.05,
    initial_capital=10000
)

# Carregar dados e executar
backtest.load_klines_data('BTCUSDT', klines)
result = backtest.run_backtest('BTCUSDT', start_date, end_date)

print(f"Win Rate: {result.win_rate:.2%}")
print(f"Sharpe Ratio: {result.sharpe_ratio:.2f}")
print(f"Total PnL: ${result.total_pnl:.2f}")
```

## Aviso de Risco

⚠️ **IMPORTANTE**: Este software é fornecido apenas para fins **educacionais e de pesquisa**. 

Trading de criptomoedas envolve riscos significativos de perda financeira. Não utilize este software para trading real sem:
1. Compreender completamente os riscos
2. Realizar backtests extensivos
3. Testar em paper trading
4. Consultar profissionais financeiros

## Licença

MIT License

## Contribuição

Este projeto implementa 25 tarefas para criar um sistema completo de trading algorítmico. Consulte [RELEASE_NOTES.md](./RELEASE_NOTES.md) para detalhes.